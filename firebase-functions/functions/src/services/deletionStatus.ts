import * as admin from "firebase-admin";
import { ttlTimestampFor } from "./ttlPolicies";

export type ClientSurface = "member_app" | "trainer_app";

export interface DeletionStatusDoc {
  uid: string;
  status: "requested" | "backend_cleared" | "client_cleanup_pending" | "verified_complete";
  requiredClientSurfaces: ClientSurface[];
  clientCleanup: Record<string, {
    acknowledgedAt: number;
    details?: Record<string, unknown>;
  }>;
  backendClearedAt?: number;
  runId?: string;
  updatedAt: number;
  expiresAt: admin.firestore.Timestamp;
}

export function deletionStatusRef(db: admin.firestore.Firestore, uid: string) {
  return db.collection("deletion_status").doc(uid);
}

function sanitizeRequiredSurfaces(input: string[] | undefined): ClientSurface[] {
  const allowed: ClientSurface[] = ["member_app", "trainer_app"];
  const filtered = (input ?? ["member_app"]).filter((value): value is ClientSurface =>
    allowed.includes(value as ClientSurface),
  );
  return Array.from(new Set(filtered));
}

export async function markBackendCleared(
  db: admin.firestore.Firestore,
  uid: string,
  runId: string,
  requiredClientSurfaces?: string[],
): Promise<void> {
  const now = Date.now();
  const surfaces = sanitizeRequiredSurfaces(requiredClientSurfaces);
  const ref = deletionStatusRef(db, uid);
  const snap = await ref.get();
  const current = (snap.data() ?? {}) as Partial<DeletionStatusDoc>;
  const currentCleanup = (current.clientCleanup ?? {}) as Record<string, unknown>;

  const allRequiredCleared = surfaces.length === 0
    || surfaces.every((surface) => Boolean(currentCleanup[surface]));

  await ref.set(
    {
      uid,
      status: allRequiredCleared ? "verified_complete" : "client_cleanup_pending",
      requiredClientSurfaces: surfaces,
      backendClearedAt: now,
      runId,
      updatedAt: now,
      expiresAt: ttlTimestampFor("deletionStatus", now),
    },
    { merge: true },
  );
}

export async function acknowledgeClientCleanup(
  db: admin.firestore.Firestore,
  uid: string,
  surface: ClientSurface,
  details?: Record<string, unknown>,
): Promise<{ status: string; completed: boolean; }> {
  const now = Date.now();
  const ref = deletionStatusRef(db, uid);
  const snap = await ref.get();
  const current = (snap.data() ?? {}) as Partial<DeletionStatusDoc>;
  const required = sanitizeRequiredSurfaces(current.requiredClientSurfaces as string[] | undefined);

  const clientCleanup = {
    ...(current.clientCleanup ?? {}),
    [surface]: {
      acknowledgedAt: now,
      details: details ?? {},
    },
  };

  const allRequiredCleared = required.length === 0
    || required.every((requiredSurface) => Boolean(clientCleanup[requiredSurface]));

  const status = allRequiredCleared && current.backendClearedAt
    ? "verified_complete"
    : (current.status ?? "requested");

  await ref.set(
    {
      uid,
      clientCleanup,
      status,
      updatedAt: now,
      expiresAt: ttlTimestampFor("deletionStatus", now),
    },
    { merge: true },
  );

  return {
    status,
    completed: status === "verified_complete",
  };
}
