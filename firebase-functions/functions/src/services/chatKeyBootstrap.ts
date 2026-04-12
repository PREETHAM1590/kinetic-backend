import * as admin from "firebase-admin";
import { buildConversationId } from "../contracts/boundary";

export interface ChatKeyBootstrapPayload {
  gymId: string;
  toUserId: string;
  conversationId?: string;
  keyBase64: string;
  createdAt: number;
}

export interface ChatKeyBootstrapResult {
  conversationId: string;
  status: "BOOTSTRAPPED" | "ALREADY_PRESENT";
}

export class ChatKeyBootstrapError extends Error {
  constructor(
    public code: "invalid-argument" | "permission-denied" | "not-found",
    message: string,
    public details?: Record<string, unknown>,
  ) {
    super(message);
  }
}

function getParticipantRole(
  memberDoc: admin.firestore.DocumentSnapshot,
  trainerDoc: admin.firestore.DocumentSnapshot,
): "member" | "trainer" | null {
  if (memberDoc.exists) {
    return "member";
  }
  if (trainerDoc.exists) {
    return "trainer";
  }
  return null;
}

function assertConversationId(
  gymId: string,
  requesterUid: string,
  toUserId: string,
  providedConversationId?: string,
): string {
  const canonicalConversationId = buildConversationId(gymId, requesterUid, toUserId);
  if (!providedConversationId) {
    return canonicalConversationId;
  }
  if (providedConversationId !== canonicalConversationId) {
    throw new ChatKeyBootstrapError(
      "invalid-argument",
      "conversationId does not match canonical participant mapping",
      {
        providedConversationId,
        canonicalConversationId,
      },
    );
  }
  return canonicalConversationId;
}

export async function bootstrapConversationKeyForParticipants(
  db: admin.firestore.Firestore,
  requesterUid: string,
  payload: ChatKeyBootstrapPayload,
): Promise<ChatKeyBootstrapResult> {
  const { gymId, toUserId, keyBase64, createdAt } = payload;

  const conversationId = assertConversationId(
    gymId,
    requesterUid,
    toUserId,
    payload.conversationId,
  );

  const [fromAsMember, fromAsTrainer, toAsMember, toAsTrainer] = await Promise.all([
    db.collection("gyms").doc(gymId).collection("members").doc(requesterUid).get(),
    db.collection("gyms").doc(gymId).collection("trainers").doc(requesterUid).get(),
    db.collection("gyms").doc(gymId).collection("members").doc(toUserId).get(),
    db.collection("gyms").doc(gymId).collection("trainers").doc(toUserId).get(),
  ]);

  const requesterRole = getParticipantRole(fromAsMember, fromAsTrainer);
  const recipientRole = getParticipantRole(toAsMember, toAsTrainer);

  if (!requesterRole || !recipientRole) {
    throw new ChatKeyBootstrapError(
      "not-found",
      "One or both users are not found in gym",
      {
        requesterUid,
        toUserId,
        gymId,
      },
    );
  }

  const requesterData = requesterRole === "member" ? fromAsMember.data() ?? {} : fromAsTrainer.data() ?? {};
  const recipientData = recipientRole === "member" ? toAsMember.data() ?? {} : toAsTrainer.data() ?? {};

  const hasRelationship =
    // member -> assigned trainer
    (requesterRole === "member" && recipientRole === "trainer" && requesterData.trainerId === toUserId) ||
    // trainer -> assigned member
    (requesterRole === "trainer" && recipientRole === "member" && recipientData.trainerId === requesterUid) ||
    // trainer -> trainer
    (requesterRole === "trainer" && recipientRole === "trainer");

  if (!hasRelationship) {
    throw new ChatKeyBootstrapError(
      "permission-denied",
      "No trainer relationship between users",
      {
        requesterUid,
        toUserId,
        gymId,
      },
    );
  }

  const requesterKeyRef = db.collection("user_keys")
    .doc(requesterUid)
    .collection("conversation_keys")
    .doc(conversationId);
  const requesterKeySnap = await requesterKeyRef.get();

  if (!requesterKeySnap.exists) {
    throw new ChatKeyBootstrapError(
      "not-found",
      "Requester conversation key not found",
      {
        requesterUid,
        conversationId,
      },
    );
  }

  const sourceKeyRaw = requesterKeySnap.get("keyBase64");
  const sourceKeyBase64 = typeof sourceKeyRaw === "string" ? sourceKeyRaw : undefined;
  const sourceCreatedAt = requesterKeySnap.get("createdAt");

  if (typeof sourceKeyBase64 !== "string" || sourceKeyBase64.length === 0) {
    throw new ChatKeyBootstrapError(
      "invalid-argument",
      "Requester conversation key has invalid keyBase64",
      {
        requesterUid,
        conversationId,
      },
    );
  }

  if (sourceKeyBase64 !== keyBase64 || Number(sourceCreatedAt) !== createdAt) {
    throw new ChatKeyBootstrapError(
      "permission-denied",
      "Requester key metadata parity check failed",
      {
        requesterUid,
        conversationId,
      },
    );
  }

  const recipientKeyRef = db.collection("user_keys")
    .doc(toUserId)
    .collection("conversation_keys")
    .doc(conversationId);
  const recipientKeySnap = await recipientKeyRef.get();

  if (recipientKeySnap.exists) {
    return {
      conversationId,
      status: "ALREADY_PRESENT",
    };
  }

  await recipientKeyRef.set({
    keyBase64: sourceKeyBase64,
    createdAt,
    bootstrappedBy: requesterUid,
    bootstrappedAt: Date.now(),
  });

  return {
    conversationId,
    status: "BOOTSTRAPPED",
  };
}
