import * as admin from "firebase-admin";

const CHAT_MESSAGE_DELETE_BATCH_SIZE = 200;
const MAX_CHAT_MESSAGES_PER_OPERATION = 500;
const MAX_TREE_DOCS_PER_OPERATION = 250;
const MAX_BOOKING_DOCS_PER_OPERATION = 100;
const MAX_CONVERSATIONS_PER_OPERATION = 25;
const MAX_AUDIT_LOG_DOCS_PER_OPERATION = 200;
const BOOKINGS_BY_USER_OPERATION = "bookingsByUser";
const CONVERSATIONS_BY_USER_OPERATION = "conversationsByUser";
const AUDIT_LOGS_BY_USER_OPERATION = "auditLogsByUser";

export type DeletionStatus = "in_progress" | "partial_failure" | "completed";

export interface DeletionCheckpoint {
  runId: string;
  uid: string;
  nextCursor: string | null;
  completedOps: number;
  status: DeletionStatus;
}

export interface DeletionFailure {
  operationId: string;
  message: string;
}

export interface DeletionOperation {
  id: string;
  execute: (hooks?: DeletionOperationHooks) => Promise<void>;
}

export interface DeletionPlan {
  uid: string;
  gymIds: string[];
  operations: DeletionOperation[];
}

export interface DeletionChunkResult {
  runId: string;
  status: DeletionStatus;
  completedOps: number;
  totalOps: number;
  remainingOps: number;
  nextCursor: string | null;
  failures: DeletionFailure[];
}

export interface DeletionChunkHooks {
  operationHooks?: DeletionOperationHooks;
  onOperationComplete?: (context: {
    operationId: string;
    completedOps: number;
  }) => Promise<void>;
}

export interface DeletionOperationHooks {
  assertLease?: () => Promise<void>;
  heartbeat?: () => Promise<void>;
}

function toErrorMessage(error: unknown): string {
  if (error instanceof Error) {
    return error.message;
  }
  return String(error);
}

interface QueryDeleteResult {
  deletedCount: number;
  hasMore: boolean;
}

async function deleteDocumentTreeWithBudget(
  docRef: admin.firestore.DocumentReference,
  budget: { remaining: number },
  hooks?: DeletionOperationHooks,
): Promise<boolean> {
  if (budget.remaining <= 0) {
    return false;
  }

  const subcollections = await docRef.listCollections();
  for (const subcollection of subcollections) {
    while (budget.remaining > 0) {
      const fetchLimit = Math.min(CHAT_MESSAGE_DELETE_BATCH_SIZE, budget.remaining);
      const snapshot = await subcollection.limit(fetchLimit).get();
      if (snapshot.empty) {
        break;
      }

      for (const childDoc of snapshot.docs) {
        const childCompleted = await deleteDocumentTreeWithBudget(childDoc.ref, budget, hooks);
        if (!childCompleted) {
          return false;
        }
      }

      if (snapshot.size < fetchLimit) {
        break;
      }
    }

    if (budget.remaining <= 0) {
      return false;
    }
  }

  if (budget.remaining <= 0) {
    return false;
  }

  if (hooks?.assertLease) {
    await hooks.assertLease();
  }
  await docRef.delete();
  budget.remaining -= 1;
  if (hooks?.heartbeat) {
    await hooks.heartbeat();
  }
  return true;
}

async function deleteQueryInBatches(
  db: admin.firestore.Firestore,
  query: admin.firestore.Query,
  maxDeletes: number,
  batchSize: number = CHAT_MESSAGE_DELETE_BATCH_SIZE,
  hooks?: DeletionOperationHooks,
): Promise<QueryDeleteResult> {
  let deletedCount = 0;

  while (deletedCount < maxDeletes) {
    const remainingBudget = maxDeletes - deletedCount;
    const fetchLimit = Math.min(batchSize, remainingBudget);
    if (fetchLimit <= 0) {
      break;
    }

    const snapshot = await query.limit(fetchLimit).get();
    if (snapshot.empty) {
      return { deletedCount, hasMore: false };
    }

    const batch = db.batch();
    for (const doc of snapshot.docs) {
      batch.delete(doc.ref);
    }
    if (hooks?.assertLease) {
      await hooks.assertLease();
    }
    await batch.commit();
    if (hooks?.heartbeat) {
      await hooks.heartbeat();
    }
    deletedCount += snapshot.size;

    if (snapshot.size < fetchLimit) {
      return { deletedCount, hasMore: false };
    }
  }

  return {
    deletedCount,
    hasMore: await hasQueryResults(query),
  };
}

async function deleteDocumentTree(
  docRef: admin.firestore.DocumentReference,
  maxDeletes: number = MAX_TREE_DOCS_PER_OPERATION,
  hooks?: DeletionOperationHooks,
): Promise<void> {
  const completed = await deleteDocumentTreeWithBudget(docRef, { remaining: maxDeletes }, hooks);
  if (!completed) {
    throw new Error(`Deletion operation '${docRef.path}' exceeded per-run budget`);
  }
}

async function deleteDocumentWithHooks(
  docRef: admin.firestore.DocumentReference,
  hooks?: DeletionOperationHooks,
): Promise<void> {
  if (hooks?.assertLease) {
    await hooks.assertLease();
  }
  await docRef.delete();
  if (hooks?.heartbeat) {
    await hooks.heartbeat();
  }
}

async function cleanConversationForUser(
  db: admin.firestore.Firestore,
  conversationRef: admin.firestore.DocumentReference,
  uid: string,
  hooks?: DeletionOperationHooks,
): Promise<void> {
  const sentMessageDeleteResult = await deleteQueryInBatches(
    db,
    conversationRef.collection("messages").where("fromUserId", "==", uid),
    MAX_CHAT_MESSAGES_PER_OPERATION,
    CHAT_MESSAGE_DELETE_BATCH_SIZE,
    hooks,
  );
  if (sentMessageDeleteResult.hasMore) {
    throw new Error(`Conversation cleanup '${conversationRef.path}' exceeded sent-message budget`);
  }

  const receivedMessageDeleteResult = await deleteQueryInBatches(
    db,
    conversationRef.collection("messages").where("toUserId", "==", uid),
    MAX_CHAT_MESSAGES_PER_OPERATION,
    CHAT_MESSAGE_DELETE_BATCH_SIZE,
    hooks,
  );
  if (receivedMessageDeleteResult.hasMore) {
    throw new Error(`Conversation cleanup '${conversationRef.path}' exceeded received-message budget`);
  }

  const conversationSnap = await conversationRef.get();
  if (!conversationSnap.exists) {
    return;
  }

  const conversationData = conversationSnap.data() ?? {};
  const participants = Array.isArray(conversationData.participants)
    ? conversationData.participants
      .filter((value): value is string => typeof value === "string" && value.length > 0)
    : [];

  if (!participants.includes(uid)) {
    return;
  }

  const remainingParticipants = participants.filter((participant) => participant !== uid);
  if (remainingParticipants.length === 0) {
    const allMessageDeleteResult = await deleteQueryInBatches(
      db,
      conversationRef.collection("messages"),
      MAX_CHAT_MESSAGES_PER_OPERATION,
      CHAT_MESSAGE_DELETE_BATCH_SIZE,
      hooks,
    );
    if (allMessageDeleteResult.hasMore) {
      throw new Error(`Conversation cleanup '${conversationRef.path}' exceeded remaining-message budget`);
    }
    await conversationRef.delete();
    return;
  }

  if (hooks?.assertLease) {
    await hooks.assertLease();
  }
  await conversationRef.set(
    { participants: remainingParticipants },
    { merge: true },
  );
  if (hooks?.heartbeat) {
    await hooks.heartbeat();
  }

  const finalSentSweep = await deleteQueryInBatches(
    db,
    conversationRef.collection("messages").where("fromUserId", "==", uid),
    MAX_CHAT_MESSAGES_PER_OPERATION,
    CHAT_MESSAGE_DELETE_BATCH_SIZE,
    hooks,
  );
  if (finalSentSweep.hasMore) {
    throw new Error(`Conversation cleanup '${conversationRef.path}' exceeded final sent-message sweep budget`);
  }

  const finalReceivedSweep = await deleteQueryInBatches(
    db,
    conversationRef.collection("messages").where("toUserId", "==", uid),
    MAX_CHAT_MESSAGES_PER_OPERATION,
    CHAT_MESSAGE_DELETE_BATCH_SIZE,
    hooks,
  );
  if (finalReceivedSweep.hasMore) {
    throw new Error(`Conversation cleanup '${conversationRef.path}' exceeded final received-message sweep budget`);
  }

  const gymId = typeof conversationData.gymId === "string" ? conversationData.gymId : null;
  for (const participantId of participants) {
    if (participantId === uid) {
      continue;
    }

    await deleteDocumentWithHooks(
      db.collection("users").doc(participantId).collection("messages").doc(conversationRef.id),
      hooks,
    );
    await deleteDocumentWithHooks(
      db.collection("user_keys").doc(participantId).collection("conversation_keys").doc(conversationRef.id),
      hooks,
    );
    if (gymId) {
      await deleteDocumentWithHooks(
        db.collection("gyms").doc(gymId).collection("trainers").doc(participantId).collection("conversations").doc(conversationRef.id),
        hooks,
      );
    }
  }
}

async function hasQueryResults(query: admin.firestore.Query): Promise<boolean> {
  const snapshot = await query.limit(1).get();
  return !snapshot.empty;
}

async function deleteBookingsForUser(
  db: admin.firestore.Firestore,
  uid: string,
  hooks?: DeletionOperationHooks,
): Promise<void> {
  const bookingQuery = db.collectionGroup("bookings").where("userId", "==", uid);
  const bookingSnapshot = await bookingQuery.limit(MAX_BOOKING_DOCS_PER_OPERATION).get();
  const bookingDocs = [...bookingSnapshot.docs]
    .sort((left, right) => left.ref.path.localeCompare(right.ref.path));

  for (const bookingDoc of bookingDocs) {
    await deleteDocumentTree(bookingDoc.ref, MAX_TREE_DOCS_PER_OPERATION, hooks);
  }

  if (
    bookingSnapshot.size === MAX_BOOKING_DOCS_PER_OPERATION
    && await hasQueryResults(bookingQuery)
  ) {
    throw new Error(`Booking cleanup exceeded per-run budget for uid '${uid}'`);
  }
}

async function cleanConversationsForUser(
  db: admin.firestore.Firestore,
  uid: string,
  hooks?: DeletionOperationHooks,
): Promise<void> {
  const conversationQuery = db.collection("conversations").where("participants", "array-contains", uid);
  const conversationSnapshot = await conversationQuery.limit(MAX_CONVERSATIONS_PER_OPERATION).get();
  const conversationDocs = [...conversationSnapshot.docs]
    .sort((left, right) => left.ref.path.localeCompare(right.ref.path));

  for (const conversationDoc of conversationDocs) {
    await cleanConversationForUser(db, conversationDoc.ref, uid, hooks);
  }

  if (
    conversationSnapshot.size === MAX_CONVERSATIONS_PER_OPERATION
    && await hasQueryResults(conversationQuery)
  ) {
    throw new Error(`Conversation cleanup exceeded per-run budget for uid '${uid}'`);
  }
}

async function deleteAuditLogsForUser(
  db: admin.firestore.Firestore,
  uid: string,
  hooks?: DeletionOperationHooks,
): Promise<void> {
  const auditDeleteResult = await deleteQueryInBatches(
    db,
    db.collection("audit_logs").where("uid", "==", uid),
    MAX_AUDIT_LOG_DOCS_PER_OPERATION,
    CHAT_MESSAGE_DELETE_BATCH_SIZE,
    hooks,
  );
  if (auditDeleteResult.hasMore) {
    throw new Error(`Audit log cleanup exceeded per-run budget for uid '${uid}'`);
  }
}

function buildOperationFromId(
  db: admin.firestore.Firestore,
  uid: string,
  operationId: string,
): DeletionOperation {
  if (operationId === BOOKINGS_BY_USER_OPERATION) {
    return {
      id: operationId,
      execute: async (hooks?: DeletionOperationHooks) => {
        await deleteBookingsForUser(db, uid, hooks);
      },
    };
  }

  if (operationId === CONVERSATIONS_BY_USER_OPERATION) {
    return {
      id: operationId,
      execute: async (hooks?: DeletionOperationHooks) => {
        await cleanConversationsForUser(db, uid, hooks);
      },
    };
  }

  if (operationId === AUDIT_LOGS_BY_USER_OPERATION) {
    return {
      id: operationId,
      execute: async (hooks?: DeletionOperationHooks) => {
        await deleteAuditLogsForUser(db, uid, hooks);
      },
    };
  }

  if (operationId.startsWith("conversations/")) {
    const conversationRef = db.doc(operationId);
    return {
      id: operationId,
      execute: async (hooks?: DeletionOperationHooks) => {
        await cleanConversationForUser(db, conversationRef, uid, hooks);
      },
    };
  }

  if (operationId.split("/").length % 2 !== 0) {
    throw new Error(`Invalid deletion operation id '${operationId}'`);
  }

  const docRef = db.doc(operationId);
  return {
    id: operationId,
    execute: async (hooks?: DeletionOperationHooks) => {
      await deleteDocumentTree(docRef, MAX_TREE_DOCS_PER_OPERATION, hooks);
    },
  };
}

export async function discoverGymIds(db: admin.firestore.Firestore, uid: string): Promise<string[]> {
  const gymIds = new Set<string>();

  const userSnap = await db.collection("users").doc(uid).get();
  const userData = userSnap.data() ?? {};
  const profileGymIds = Array.isArray(userData.gymIds)
    ? userData.gymIds.filter((value): value is string => typeof value === "string" && value.length > 0)
    : [];
  for (const gymId of profileGymIds) {
    gymIds.add(gymId);
  }
  if (typeof userData.gymId === "string" && userData.gymId.length > 0) {
    gymIds.add(userData.gymId);
  }

  const memberQuery = await db
    .collectionGroup("members")
    .where(admin.firestore.FieldPath.documentId(), "==", uid)
    .get();
  for (const doc of memberQuery.docs) {
    const gymId = doc.ref.parent.parent?.id;
    if (gymId) {
      gymIds.add(gymId);
    }
  }

  const trainerQuery = await db
    .collectionGroup("trainers")
    .where(admin.firestore.FieldPath.documentId(), "==", uid)
    .get();
  for (const doc of trainerQuery.docs) {
    const gymId = doc.ref.parent.parent?.id;
    if (gymId) {
      gymIds.add(gymId);
    }
  }

  return Array.from(gymIds).sort((left, right) => left.localeCompare(right));
}

export async function buildDeletionPlan(db: admin.firestore.Firestore, uid: string): Promise<DeletionPlan> {
  const operations: DeletionOperation[] = [];
  const gymIds = await discoverGymIds(db, uid);

  operations.push(buildOperationFromId(db, uid, BOOKINGS_BY_USER_OPERATION));
  operations.push(buildOperationFromId(db, uid, CONVERSATIONS_BY_USER_OPERATION));
  operations.push(buildOperationFromId(db, uid, AUDIT_LOGS_BY_USER_OPERATION));

  const userRef = db.collection("users").doc(uid);
  const userSnap = await userRef.get();
  if (userSnap.exists) {
    operations.push(buildOperationFromId(db, uid, userRef.path));
  }

  for (const gymId of gymIds) {
    const memberRef = db.collection("gyms").doc(gymId).collection("members").doc(uid);
    if ((await memberRef.get()).exists) {
      operations.push(buildOperationFromId(db, uid, memberRef.path));
    }

    const trainerRef = db.collection("gyms").doc(gymId).collection("trainers").doc(uid);
    if ((await trainerRef.get()).exists) {
      operations.push(buildOperationFromId(db, uid, trainerRef.path));
    }

  }

  const userKeysRef = db.collection("user_keys").doc(uid);
  if ((await userKeysRef.get()).exists) {
    operations.push(buildOperationFromId(db, uid, userKeysRef.path));
  }

  operations.sort((left, right) => left.id.localeCompare(right.id));

  return {
    uid,
    gymIds,
    operations,
  };
}

export function operationIdsFromPlan(plan: DeletionPlan): string[] {
  return plan.operations.map((operation) => operation.id);
}

export function hydrateDeletionPlan(
  db: admin.firestore.Firestore,
  uid: string,
  gymIds: string[],
  operationIds: string[],
): DeletionPlan {
  return {
    uid,
    gymIds: [...gymIds],
    operations: operationIds.map((operationId) => buildOperationFromId(db, uid, operationId)),
  };
}

export async function executeDeletionChunk(
  plan: DeletionPlan,
  runId: string,
  cursor: number,
  maxOperationsPerRun: number,
  hooks?: DeletionChunkHooks,
): Promise<DeletionChunkResult> {
  if (!Number.isInteger(cursor) || cursor < 0 || cursor > plan.operations.length) {
    throw new Error("Invalid deletion cursor");
  }
  if (!Number.isInteger(maxOperationsPerRun) || maxOperationsPerRun < 1) {
    throw new Error("maxOperationsPerRun must be a positive integer");
  }

  let index = cursor;
  let processedOps = 0;
  const failures: DeletionFailure[] = [];

  while (processedOps < maxOperationsPerRun && index < plan.operations.length) {
    const operation = plan.operations[index];
    try {
      await operation.execute(hooks?.operationHooks);
      index += 1;
      if (hooks?.onOperationComplete) {
        await hooks.onOperationComplete({
          operationId: operation.id,
          completedOps: index,
        });
      }
    } catch (error) {
      failures.push({
        operationId: operation.id,
        message: toErrorMessage(error),
      });
      processedOps += 1;
      break;
    }
    processedOps += 1;
  }

  const completedOps = index;
  const remainingOps = Math.max(plan.operations.length - completedOps, 0);
  const nextCursor = remainingOps > 0 ? String(completedOps) : null;
  let status: DeletionStatus = "in_progress";
  if (remainingOps === 0 && failures.length === 0) {
    status = "completed";
  } else if (failures.length > 0) {
    status = "partial_failure";
  }

  return {
    runId,
    status,
    completedOps,
    totalOps: plan.operations.length,
    remainingOps,
    nextCursor,
    failures,
  };
}
