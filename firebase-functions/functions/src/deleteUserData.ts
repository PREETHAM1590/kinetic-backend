import * as functions from "firebase-functions";
import * as admin from "firebase-admin";
import { createHash, randomUUID } from "crypto";
import { auditLog } from "./services/audit";
import { markBackendCleared } from "./services/deletionStatus";
import {
  buildDeletionPlan,
  DeletionCheckpoint,
  executeDeletionChunk,
  hydrateDeletionPlan,
  operationIdsFromPlan,
} from "./services/deletionLifecycle";

const DEFAULT_MAX_OPERATIONS_PER_RUN = 25;
const MAX_OPERATIONS_PER_RUN_CAP = 200;
const RUN_LEASE_DURATION_MS = 120_000;
const LEASE_RENEW_AFTER_OPERATIONS = 3;
const LEASE_RENEW_AFTER_MS = 30_000;
const STALE_DELETION_STATE_MS = 6 * 60 * 60 * 1000;
const RUN_METADATA_RETENTION_MS = 90 * 24 * 60 * 60 * 1000;

interface DeleteUserDataRequest {
  checkpoint?: Partial<DeletionCheckpoint>;
  maxOperationsPerRun?: number;
}

interface DeletionRunState {
  uid: string;
  nextCursor: number;
  status: "in_progress" | "partial_failure" | "completed";
  completedOps: number;
  totalOps: number;
  operationIds?: string[];
  gymIds?: string[];
  planHash?: string | null;
  leaseId?: string | null;
  leaseExpiresAt?: number;
}

interface DeletionRunLockState {
  uid: string;
  runId: string;
  activeDeletion?: boolean;
  leaseId?: string | null;
  leaseExpiresAt?: number;
  updatedAt?: number;
  expiresAt?: number;
}

interface ResolvedRunState {
  runId: string;
  cursor: number;
  runRef: admin.firestore.DocumentReference;
  lockRef: admin.firestore.DocumentReference;
  leaseId: string;
  operationIds: string[];
  gymIds: string[];
  planHash: string | null;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function parseRequest(data: unknown): DeleteUserDataRequest {
  if (data == null) {
    return {};
  }
  if (!isRecord(data)) {
    throw new functions.https.HttpsError("invalid-argument", "Request payload must be an object");
  }

  const request: DeleteUserDataRequest = {};

  if (data.checkpoint != null) {
    if (!isRecord(data.checkpoint)) {
      throw new functions.https.HttpsError("invalid-argument", "checkpoint must be an object");
    }
    request.checkpoint = data.checkpoint as Partial<DeletionCheckpoint>;
  }

  if (data.maxOperationsPerRun != null) {
    if (typeof data.maxOperationsPerRun !== "number" || !Number.isInteger(data.maxOperationsPerRun)) {
      throw new functions.https.HttpsError("invalid-argument", "maxOperationsPerRun must be an integer");
    }
    request.maxOperationsPerRun = data.maxOperationsPerRun;
  }

  return request;
}

function parseCursor(nextCursor: string | null | undefined): number {
  if (nextCursor == null) {
    return 0;
  }
  const parsed = Number.parseInt(nextCursor, 10);
  if (!Number.isInteger(parsed) || parsed < 0) {
    throw new functions.https.HttpsError("invalid-argument", "checkpoint.nextCursor must be a non-negative integer string");
  }
  return parsed;
}

function resolveMaxOperationsPerRun(value: number | undefined): number {
  if (value == null) {
    return DEFAULT_MAX_OPERATIONS_PER_RUN;
  }
  if (value < 1 || value > MAX_OPERATIONS_PER_RUN_CAP) {
    throw new functions.https.HttpsError(
      "invalid-argument",
      `maxOperationsPerRun must be between 1 and ${MAX_OPERATIONS_PER_RUN_CAP}`,
    );
  }
  return value;
}

function parseStringArray(value: unknown): string[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value.filter((item): item is string => typeof item === "string" && item.length > 0);
}

function computePlanHash(operationIds: string[]): string {
  return createHash("sha256").update(operationIds.join("\n")).digest("hex");
}

function getActiveLeaseId(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}

function getLeaseExpiry(value: unknown): number {
  return Number.isFinite(value) ? Number(value) : 0;
}

function isStaleActiveDeletion(
  lockData: Partial<DeletionRunLockState> | undefined,
  now: number,
): boolean {
  if (lockData?.activeDeletion !== true) {
    return false;
  }
  const updatedAt = getLeaseExpiry(lockData.updatedAt);
  return updatedAt > 0 && now - updatedAt > STALE_DELETION_STATE_MS;
}

async function resolveRunState(
  db: admin.firestore.Firestore,
  uid: string,
  checkpoint: Partial<DeletionCheckpoint> | undefined,
): Promise<ResolvedRunState> {
  const now = Date.now();
  const leaseId = randomUUID();
  const lockRef = db.collection("deletion_run_locks").doc(uid);

  if (!checkpoint?.runId) {
    const lockSnap = await lockRef.get();
    const lockData = lockSnap.data() as Partial<DeletionRunLockState> | undefined;
    const lockedRunId = typeof lockData?.runId === "string" ? lockData.runId : null;
    if (
      lockData?.activeDeletion === true
      && lockedRunId != null
      && !isStaleActiveDeletion(lockData, now)
    ) {
      return resolveRunState(db, uid, { runId: lockedRunId });
    }
  }

  if (!checkpoint?.runId) {
    const runId = randomUUID();
    const runRef = db.collection("deletion_runs").doc(runId);
    await db.runTransaction(async (tx) => {
      const lockSnap = await tx.get(lockRef);
      const lockData = lockSnap.data() as Partial<DeletionRunLockState> | undefined;
      if (lockData?.activeDeletion === true && !isStaleActiveDeletion(lockData, now)) {
        throw new functions.https.HttpsError("failed-precondition", "Deletion run is already in progress for this user");
      }
      const lockLeaseId = getActiveLeaseId(lockData?.leaseId);
      const lockLeaseExpiry = getLeaseExpiry(lockData?.leaseExpiresAt);
      if (lockLeaseId && lockLeaseExpiry > now) {
        throw new functions.https.HttpsError("failed-precondition", "Deletion run is already active");
      }

      tx.set(runRef, {
        uid,
        nextCursor: 0,
        status: "in_progress",
        completedOps: 0,
        totalOps: 0,
        operationIds: [],
        gymIds: [],
        planHash: null,
        leaseId,
        leaseExpiresAt: now + RUN_LEASE_DURATION_MS,
        expiresAt: now + RUN_METADATA_RETENTION_MS,
        createdAt: now,
        updatedAt: now,
      });

      tx.set(lockRef, {
        uid,
        runId,
        activeDeletion: true,
        leaseId,
        leaseExpiresAt: now + RUN_LEASE_DURATION_MS,
        expiresAt: now + RUN_METADATA_RETENTION_MS,
        updatedAt: now,
      }, { merge: true });
    });

    return {
      runId,
      cursor: 0,
      runRef,
      lockRef,
      leaseId,
      operationIds: [],
      gymIds: [],
      planHash: null,
    };
  }

  const runId = checkpoint.runId;
  const runRef = db.collection("deletion_runs").doc(runId);
  const resolved = await db.runTransaction(async (tx) => {
    const lockSnap = await tx.get(lockRef);
    const lockData = lockSnap.data() as Partial<DeletionRunLockState> | undefined;
    const lockedRunId = typeof lockData?.runId === "string" ? lockData.runId : null;
    if (
      lockData?.activeDeletion === true
      && lockedRunId != null
      && lockedRunId !== runId
      && !isStaleActiveDeletion(lockData, now)
    ) {
      throw new functions.https.HttpsError("failed-precondition", "Different deletion run is already in progress for this user");
    }
    const lockLeaseId = getActiveLeaseId(lockData?.leaseId);
    const lockLeaseExpiry = getLeaseExpiry(lockData?.leaseExpiresAt);
    if (lockLeaseId && lockLeaseExpiry > now) {
      throw new functions.https.HttpsError("failed-precondition", "Deletion run is already active");
    }

    const runSnap = await tx.get(runRef);
    if (!runSnap.exists) {
      throw new functions.https.HttpsError("invalid-argument", "checkpoint.runId does not exist");
    }

    const runData = runSnap.data() as Partial<DeletionRunState> | undefined;
    if (!runData || runData.uid !== uid) {
      throw new functions.https.HttpsError("permission-denied", "Checkpoint does not belong to authenticated user");
    }

    if (runData.status === "completed") {
      throw new functions.https.HttpsError("failed-precondition", "Deletion run is already completed");
    }

    const runLeaseId = getActiveLeaseId(runData.leaseId);
    const runLeaseExpiry = getLeaseExpiry(runData.leaseExpiresAt);
    if (runLeaseId && runLeaseExpiry > now) {
      throw new functions.https.HttpsError("failed-precondition", "Deletion run is already active");
    }

    const storedCursor = Number.isInteger(runData.nextCursor) && (runData.nextCursor as number) >= 0
      ? (runData.nextCursor as number)
      : 0;

    if (checkpoint?.nextCursor != null && parseCursor(checkpoint.nextCursor) !== storedCursor) {
      throw new functions.https.HttpsError("invalid-argument", "checkpoint.nextCursor is stale for this runId");
    }

    tx.set(runRef, {
      leaseId,
      leaseExpiresAt: now + RUN_LEASE_DURATION_MS,
      expiresAt: now + RUN_METADATA_RETENTION_MS,
      updatedAt: now,
    }, { merge: true });

    tx.set(lockRef, {
      uid,
      runId,
      activeDeletion: true,
      leaseId,
      leaseExpiresAt: now + RUN_LEASE_DURATION_MS,
      expiresAt: now + RUN_METADATA_RETENTION_MS,
      updatedAt: now,
    }, { merge: true });

    return {
      storedCursor,
      operationIds: parseStringArray(runData.operationIds),
      gymIds: parseStringArray(runData.gymIds),
      planHash: typeof runData.planHash === "string" ? runData.planHash : null,
    };
  });

  return {
    runId,
    cursor: resolved.storedCursor,
    runRef,
    lockRef,
    leaseId,
    operationIds: resolved.operationIds,
    gymIds: resolved.gymIds,
    planHash: resolved.planHash,
  };
}

async function persistPlanSnapshot(
  db: admin.firestore.Firestore,
  runRef: admin.firestore.DocumentReference,
  lockRef: admin.firestore.DocumentReference,
  runId: string,
  leaseId: string,
  operationIds: string[],
  gymIds: string[],
  planHash: string,
): Promise<void> {
  await db.runTransaction(async (tx) => {
    const [runSnap, lockSnap] = await Promise.all([
      tx.get(runRef),
      tx.get(lockRef),
    ]);

    if (!runSnap.exists) {
      throw new functions.https.HttpsError("failed-precondition", "Deletion run is missing");
    }
    const runData = runSnap.data() as Partial<DeletionRunState> | undefined;
    if (!runData || runData.leaseId !== leaseId) {
      throw new functions.https.HttpsError("failed-precondition", "Deletion run lock is stale");
    }

    const lockData = lockSnap.data() as Partial<DeletionRunLockState> | undefined;
    if (!lockData || lockData.runId !== runId || lockData.leaseId !== leaseId) {
      throw new functions.https.HttpsError("failed-precondition", "Deletion user lock is stale");
    }

    const now = Date.now();
    tx.set(runRef, {
      operationIds,
      gymIds,
      planHash,
      totalOps: operationIds.length,
      leaseExpiresAt: now + RUN_LEASE_DURATION_MS,
      expiresAt: now + RUN_METADATA_RETENTION_MS,
      updatedAt: now,
    }, { merge: true });

    tx.set(lockRef, {
      runId,
      activeDeletion: true,
      leaseId,
      leaseExpiresAt: now + RUN_LEASE_DURATION_MS,
      expiresAt: now + RUN_METADATA_RETENTION_MS,
      updatedAt: now,
    }, { merge: true });
  });
}

async function renewRunLease(
  db: admin.firestore.Firestore,
  runRef: admin.firestore.DocumentReference,
  lockRef: admin.firestore.DocumentReference,
  runId: string,
  leaseId: string,
): Promise<void> {
  await db.runTransaction(async (tx) => {
    const [runSnap, lockSnap] = await Promise.all([
      tx.get(runRef),
      tx.get(lockRef),
    ]);
    if (!runSnap.exists) {
      throw new functions.https.HttpsError("failed-precondition", "Deletion run is missing");
    }

    const runData = runSnap.data() as Partial<DeletionRunState> | undefined;
    if (!runData || runData.leaseId !== leaseId) {
      throw new functions.https.HttpsError("failed-precondition", "Deletion run lock is stale");
    }

    const lockData = lockSnap.data() as Partial<DeletionRunLockState> | undefined;
    if (!lockData || lockData.runId !== runId || lockData.leaseId !== leaseId) {
      throw new functions.https.HttpsError("failed-precondition", "Deletion user lock is stale");
    }

    const now = Date.now();
    tx.set(runRef, {
      leaseExpiresAt: now + RUN_LEASE_DURATION_MS,
      expiresAt: now + RUN_METADATA_RETENTION_MS,
      updatedAt: now,
    }, { merge: true });
    tx.set(lockRef, {
      runId,
      activeDeletion: true,
      leaseId,
      leaseExpiresAt: now + RUN_LEASE_DURATION_MS,
      expiresAt: now + RUN_METADATA_RETENTION_MS,
      updatedAt: now,
    }, { merge: true });
  });
}

async function assertRunLease(
  runRef: admin.firestore.DocumentReference,
  lockRef: admin.firestore.DocumentReference,
  runId: string,
  leaseId: string,
): Promise<void> {
  const [runSnap, lockSnap] = await Promise.all([
    runRef.get(),
    lockRef.get(),
  ]);
  if (!runSnap.exists) {
    throw new functions.https.HttpsError("failed-precondition", "Deletion run is missing");
  }
  const runData = runSnap.data() as Partial<DeletionRunState> | undefined;
  if (!runData || runData.leaseId !== leaseId) {
    throw new functions.https.HttpsError("failed-precondition", "Deletion run lock is stale");
  }

  const lockData = lockSnap.data() as Partial<DeletionRunLockState> | undefined;
  if (!lockData || lockData.runId !== runId || lockData.leaseId !== leaseId) {
    throw new functions.https.HttpsError("failed-precondition", "Deletion user lock is stale");
  }
}

async function persistRunOutcome(
  db: admin.firestore.Firestore,
  runRef: admin.firestore.DocumentReference,
  lockRef: admin.firestore.DocumentReference,
  runId: string,
  leaseId: string,
  uid: string,
  chunk: {
    nextCursor: string | null;
    status: "in_progress" | "partial_failure" | "completed";
    completedOps: number;
    totalOps: number;
  },
): Promise<void> {
  await db.runTransaction(async (tx) => {
    const [runSnap, lockSnap] = await Promise.all([
      tx.get(runRef),
      tx.get(lockRef),
    ]);
    if (!runSnap.exists) {
      throw new functions.https.HttpsError("failed-precondition", "Deletion run is missing");
    }
    const runData = runSnap.data() as Partial<DeletionRunState> | undefined;
    if (!runData || runData.leaseId !== leaseId) {
      throw new functions.https.HttpsError("failed-precondition", "Deletion run lock is stale");
    }

    const lockData = lockSnap.data() as Partial<DeletionRunLockState> | undefined;
    if (!lockData || lockData.runId !== runId || lockData.leaseId !== leaseId) {
      throw new functions.https.HttpsError("failed-precondition", "Deletion user lock is stale");
    }

    const now = Date.now();
    tx.set(runRef, {
      uid,
      nextCursor: chunk.nextCursor == null ? chunk.totalOps : Number.parseInt(chunk.nextCursor, 10),
      status: chunk.status,
      completedOps: chunk.completedOps,
      totalOps: chunk.totalOps,
      updatedAt: now,
      completedAt: chunk.status === "completed" ? now : null,
      leaseId: null,
      leaseExpiresAt: 0,
      expiresAt: now + RUN_METADATA_RETENTION_MS,
    }, { merge: true });

    tx.set(lockRef, {
      uid,
      runId,
      activeDeletion: chunk.status !== "completed",
      leaseId: null,
      leaseExpiresAt: 0,
      expiresAt: now + RUN_METADATA_RETENTION_MS,
      updatedAt: now,
    }, { merge: true });
  });
}

/**
 * Server-side GDPR/DPDP right-to-erasure handler.
 * Deletes all Firestore data owned by the calling user before
 * the client deletes the Firebase Auth account.
 *
 * Called from the Android client via Firebase Functions callable.
 * Supports resumable bounded execution through checkpoint metadata.
 */
export const deleteUserData = functions.https.onCall(async (data, context) => {
  if (!context.auth) {
    throw new functions.https.HttpsError("unauthenticated", "Must be authenticated");
  }
  if (!context.app) {
    throw new functions.https.HttpsError("failed-precondition", "App Check token is required");
  }

  const uid = context.auth.uid;
  const request = parseRequest(data);
  const checkpoint = request.checkpoint;
  const maxOperationsPerRun = resolveMaxOperationsPerRun(request.maxOperationsPerRun);
  if (checkpoint?.uid && checkpoint.uid !== uid) {
    throw new functions.https.HttpsError("permission-denied", "Checkpoint does not belong to authenticated user");
  }
  if (checkpoint?.runId != null && typeof checkpoint.runId !== "string") {
    throw new functions.https.HttpsError("invalid-argument", "checkpoint.runId must be a string");
  }

  const db = admin.firestore();
  const runState = await resolveRunState(db, uid, checkpoint);
  const runId = runState.runId;
  const cursor = runState.cursor;
  let plan = hydrateDeletionPlan(db, uid, runState.gymIds, runState.operationIds);
  let operationIds = runState.operationIds;
  let gymIds = runState.gymIds;
  let planHash = runState.planHash;

  if (operationIds.length === 0) {
    const discoveredPlan = await buildDeletionPlan(db, uid);
    operationIds = operationIdsFromPlan(discoveredPlan);
    gymIds = discoveredPlan.gymIds;
    planHash = computePlanHash(operationIds);
    await persistPlanSnapshot(db, runState.runRef, runState.lockRef, runId, runState.leaseId, operationIds, gymIds, planHash);
    plan = discoveredPlan;
  } else {
    const computedHash = computePlanHash(operationIds);
    if (planHash && planHash !== computedHash) {
      throw new functions.https.HttpsError("failed-precondition", "Stored deletion plan hash mismatch");
    }
    if (!planHash) {
      planHash = computedHash;
      await persistPlanSnapshot(db, runState.runRef, runState.lockRef, runId, runState.leaseId, operationIds, gymIds, planHash);
    }
    plan = hydrateDeletionPlan(db, uid, gymIds, operationIds);
  }

  if (cursor > plan.operations.length) {
    throw new functions.https.HttpsError("invalid-argument", "checkpoint.nextCursor exceeds available deletion plan length");
  }

  let leaseSignalsSinceRenewal = 0;
  let lastLeaseRenewalAt = Date.now();
  const maybeRenewLease = async (): Promise<void> => {
    leaseSignalsSinceRenewal += 1;
    const now = Date.now();
    if (
      leaseSignalsSinceRenewal < LEASE_RENEW_AFTER_OPERATIONS
      && now - lastLeaseRenewalAt < LEASE_RENEW_AFTER_MS
    ) {
      return;
    }
    await renewRunLease(db, runState.runRef, runState.lockRef, runId, runState.leaseId);
    leaseSignalsSinceRenewal = 0;
    lastLeaseRenewalAt = now;
  };

  const chunkHooks = {
    operationHooks: {
      assertLease: async () => {
        await assertRunLease(runState.runRef, runState.lockRef, runId, runState.leaseId);
      },
      heartbeat: async () => {
        await maybeRenewLease();
      },
    },
    onOperationComplete: async () => {
      await maybeRenewLease();
    },
  };

  let chunk = await executeDeletionChunk(plan, runId, cursor, maxOperationsPerRun, chunkHooks);

  const nextCheckpoint: DeletionCheckpoint = {
    runId,
    uid,
    nextCursor: chunk.nextCursor,
    completedOps: chunk.completedOps,
    status: chunk.status,
  };

  await persistRunOutcome(db, runState.runRef, runState.lockRef, runId, runState.leaseId, uid, {
    nextCursor: chunk.nextCursor,
    status: chunk.status,
    completedOps: chunk.completedOps,
    totalOps: chunk.totalOps,
  });

  
  if (chunk.status === "completed" && chunk.failures.length === 0) {
    const role = context.auth.token?.role;
    const requiredClientSurfaces = role === "trainer"
      ? ["trainer_app"]
      : ["member_app"];
    await markBackendCleared(db, uid, runId, requiredClientSurfaces);
  }

  const uidHash = createHash("sha256").update(uid).digest("hex");
  await auditLog({
    action: "account_deletion",
    uid,
    metadata: {
      uidHash,
      runId,
      status: chunk.status,
      completedOps: chunk.completedOps,
      remainingOps: chunk.remainingOps,
      totalOps: chunk.totalOps,
      nextCursor: chunk.nextCursor,
      maxOperationsPerRun,
      gymIds,
      failures: chunk.failures,
    },
  });

  return {
    success: chunk.status === "completed" && chunk.failures.length === 0,
    partialFailure: chunk.status === "partial_failure",
    status: chunk.status,
    runId,
    completedOps: chunk.completedOps,
    remainingOps: chunk.remainingOps,
    totalOps: chunk.totalOps,
    nextCursor: chunk.nextCursor,
    checkpoint: nextCheckpoint,
    failures: chunk.failures,
  };
});



