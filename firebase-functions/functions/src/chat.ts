import * as functions from "firebase-functions";
import * as admin from "firebase-admin";
import { z } from "zod";
import { buildConversationId, ChatBoundaryRequest, ChatMessageSchema } from "./contracts/boundary";
import { lockHasActiveDeletion } from "./services/deletionGuard";
import {
  ChatKeyBootstrapError,
  bootstrapConversationKeyForParticipants,
} from "./services/chatKeyBootstrap";
import { withRequestBoundary } from "./middleware/requestBoundary";

const FUNCTION_OPTIONS: functions.RuntimeOptions = { maxInstances: 10 };

const ChatKeyBootstrapSchema = z.object({
  gymId: z.string().min(1),
  toUserId: z.string().min(1),
  conversationId: z.string().min(1).optional(),
  keyBase64: z.string().min(16).max(128).regex(/^[A-Za-z0-9+/=]+$/),
  createdAt: z.number().int().positive(),
});

export const bootstrapConversationKey = functions.runWith(FUNCTION_OPTIONS).https.onCall(async (data, context) => {
  const requestId = context.rawRequest?.get("x-request-id") ?? null;

  if (!context.auth?.uid) {
    throw new functions.https.HttpsError("unauthenticated", "Authentication required");
  }

  if (!context.app) {
    throw new functions.https.HttpsError("failed-precondition", "App Check token is required");
  }

  const parsed = ChatKeyBootstrapSchema.safeParse(data);
  if (!parsed.success) {
    throw new functions.https.HttpsError("invalid-argument", "Invalid bootstrap payload", parsed.error.issues);
  }

  try {
    const result = await bootstrapConversationKeyForParticipants(
      admin.firestore(),
      context.auth.uid,
      parsed.data,
    );

    functions.logger.info("chat_key_bootstrap_completed", {
      requestId,
      route: "chat.bootstrapConversationKey",
      uid: context.auth.uid,
      gymId: parsed.data.gymId,
      conversationId: result.conversationId,
      status: result.status,
    });

    return result;
  } catch (error) {
    if (error instanceof ChatKeyBootstrapError) {
      functions.logger.info("chat_key_bootstrap_denied", {
        requestId,
        route: "chat.bootstrapConversationKey",
        uid: context.auth.uid,
        gymId: parsed.data.gymId,
        conversationId: parsed.data.conversationId ?? null,
        code: error.code,
        details: error.details ?? null,
      });
      throw new functions.https.HttpsError(error.code, error.message, error.details);
    }
    throw error;
  }
});

export const storeChatMessage = functions.runWith(FUNCTION_OPTIONS).https.onRequest(async (req, res) => {
  const boundary = await withRequestBoundary(req, res, {
    route: "chat.storeChatMessage",
    method: "POST",
    payloadSource: "body",
    schema: ChatMessageSchema,
    invalidRequestMessage: "Invalid request",
    resolveActorUid: (payload) => payload.fromUserId,
    actorUidField: "fromUserId",
    resolveDeletionUids: (payload) => [payload.fromUserId, payload.toUserId],
    deletionErrorMessage: "Deletion in progress for one or more participants",
    buildTelemetry: (payload) => ({
      gymId: payload.gymId,
      conversationId: buildConversationId(payload.gymId, payload.fromUserId, payload.toUserId),
    }),
  });
  if (!boundary) {
    return;
  }

  const requestId = boundary.requestId;
  const db = boundary.db;
  const { fromUserId, toUserId, gymId, ciphertextBase64, timestamp } = boundary.payload as ChatBoundaryRequest;

  // Validate participants: members live in gyms/{gymId}/members, trainers in gyms/{gymId}/trainers
  const [fromAsMember, fromAsTrainer, toAsMember, toAsTrainer] = await Promise.all([
    db.collection("gyms").doc(gymId).collection("members").doc(fromUserId).get(),
    db.collection("gyms").doc(gymId).collection("trainers").doc(fromUserId).get(),
    db.collection("gyms").doc(gymId).collection("members").doc(toUserId).get(),
    db.collection("gyms").doc(gymId).collection("trainers").doc(toUserId).get(),
  ]);

  const fromDoc = fromAsMember.exists ? fromAsMember : fromAsTrainer.exists ? fromAsTrainer : null;
  const toDoc = toAsMember.exists ? toAsMember : toAsTrainer.exists ? toAsTrainer : null;

  if (!fromDoc || !toDoc) {
    functions.logger.info("chat_rejected_missing_participant", {
      requestId,
      gymId,
      fromUserId,
      toUserId,
    });
    res.status(404).json({ error: "One or both users not found in gym" });
    return;
  }

  const fromIsTrainer = !fromAsMember.exists && fromAsTrainer.exists;
  const toIsTrainer = !toAsMember.exists && toAsTrainer.exists;

  const fromData = fromDoc.data()!;
  const toData = toDoc.data()!;

  // Validate trainer-member relationship
  const hasRelationship =
    // Member messaging their assigned trainer
    (!fromIsTrainer && toIsTrainer && fromData.trainerId === toUserId) ||
    // Trainer messaging their assigned member
    (fromIsTrainer && !toIsTrainer && toData.trainerId === fromUserId) ||
    // Trainer-to-trainer communication
    (fromIsTrainer && toIsTrainer);

  if (!hasRelationship) {
    functions.logger.info("chat_rejected_relationship_missing", {
      requestId,
      gymId,
      fromUserId,
      toUserId,
    });
    res.status(403).json({ error: "No trainer relationship between users" });
    return;
  }

  // Store ONLY ciphertext; server never decrypts.
  const conversationId = buildConversationId(gymId, fromUserId, toUserId);
  const participants = [fromUserId, toUserId].sort((left, right) => left.localeCompare(right));

  // Symmetric top-level collection â€” both participants can read
  const symMsgRef = db.collection("conversations").doc(conversationId).collection("messages").doc();
  const messagePayload = {
    ciphertextBase64, // E2E encrypted â€” server cannot read this
    timestamp,
    fromUserId,
    toUserId,
  };

  // Symmetric conversation metadata at top level
  const symConvRef = db.collection("conversations").doc(conversationId);
  const conversationPayload = {
    participants,
    gymId,
    lastMessageAt: timestamp,
  };

  // Conversation metadata under sender's path (correct collection per role)
  const fromConvRef = fromIsTrainer
    ? db.collection("gyms").doc(gymId).collection("trainers").doc(fromUserId).collection("conversations").doc(conversationId)
    : db.collection("users").doc(fromUserId).collection("messages").doc(conversationId);
  const fromConversationPayload = {
    participants,
    lastMessageAt: timestamp,
    conversationRef: `conversations/${conversationId}`,
  };

  // Conversation metadata under recipient's path.
  const toConvRef = toIsTrainer
    ? db.collection("gyms").doc(gymId).collection("trainers").doc(toUserId).collection("conversations").doc(conversationId)
    : db.collection("users").doc(toUserId).collection("messages").doc(conversationId);
  const toConversationPayload = {
    participants,
    lastMessageAt: timestamp,
    conversationRef: `conversations/${conversationId}`,
  };

  try {
    await db.runTransaction(async (tx) => {
      const [fromLockSnap, toLockSnap] = await Promise.all([
        tx.get(db.collection("deletion_run_locks").doc(fromUserId)),
        tx.get(db.collection("deletion_run_locks").doc(toUserId)),
      ]);
      const fromDeletionActiveAtCommit = fromLockSnap.exists && lockHasActiveDeletion(fromLockSnap.data() ?? {});
      const toDeletionActiveAtCommit = toLockSnap.exists && lockHasActiveDeletion(toLockSnap.data() ?? {});
      if (fromDeletionActiveAtCommit || toDeletionActiveAtCommit) {
        throw new Error("deletion_in_progress");
      }

      tx.set(symMsgRef, messagePayload);
      tx.set(symConvRef, conversationPayload, { merge: true });
      tx.set(fromConvRef, fromConversationPayload, { merge: true });
      tx.set(toConvRef, toConversationPayload, { merge: true });
    });
  } catch (error) {
    if (error instanceof Error && error.message === "deletion_in_progress") {
      functions.logger.info("chat_rejected_deletion_in_progress_commit", {
        requestId,
        gymId,
        fromUserId,
        toUserId,
      });
      res.status(409).json({ error: "Deletion in progress for one or more participants" });
      return;
    }
    throw error;
  }

  const messageId = symMsgRef.id;

  // Send FCM push notification without message content.
  const toUserDoc = await db.collection("users").doc(toUserId).collection("profile").doc("data").get();
  const fcmToken = toUserDoc.exists ? toUserDoc.data()?.fcmToken : null;
  
  if (fcmToken) {
    const messaging = admin.messaging();
    try {
      await messaging.send({
        token: fcmToken,
        data: {
          type: "NEW_MESSAGE",
          fromUserId,
          conversationId,
          // No message content in notification
        },
        android: {
          priority: "high",
          notification: {
            title: "New message",
            body: "You have a new encrypted message",
          },
        },
      });
    } catch (error) {
      functions.logger.error("chat_notification_failed", {
        requestId,
        gymId,
        conversationId,
        toUserId,
        error,
      });
    }
  }

  functions.logger.info("chat_message_stored", {
    requestId,
    gymId,
    conversationId,
    fromUserId,
    toUserId,
  });

  res.status(201).json({ messageId, conversationId });
});
