import * as functions from "firebase-functions";
import * as admin from "firebase-admin";
import { z } from "zod";
import { createOrder } from "./services/razorpay";
import { auditLog } from "./services/audit";
import { lockHasActiveDeletion } from "./services/deletionGuard";
import { withRequestBoundary } from "./middleware/requestBoundary";
import { MembershipRequest, MembershipTier } from "./types";

const BaseMembershipSchema = {
  gymId: z.string().min(1),
  userId: z.string().min(1),
};

export const MembershipSchema = z.discriminatedUnion("action", [
  z.object({
    ...BaseMembershipSchema,
    action: z.literal("PAUSE"),
    pauseUntilMs: z.number().positive(),
  }),
  z.object({
    ...BaseMembershipSchema,
    action: z.literal("RESUME"),
  }),
  z.object({
    ...BaseMembershipSchema,
    action: z.literal("RENEW"),
  }),
  z.object({
    ...BaseMembershipSchema,
    action: z.literal("UPGRADE"),
    targetTier: z.string().min(1),
  }),
]);

export const TIER_PRICES_PAISE: Record<string, number> = {
  [MembershipTier.BASIC]: 49900,
  [MembershipTier.STANDARD]: 99900,
  [MembershipTier.PREMIUM]: 149900,
  [MembershipTier.ELITE]: 199900,
};

const TIER_RANK: Record<string, number> = {
  [MembershipTier.BASIC]: 1,
  [MembershipTier.STANDARD]: 2,
  [MembershipTier.PREMIUM]: 3,
  [MembershipTier.ELITE]: 4,
};

const FUNCTION_OPTIONS: functions.RuntimeOptions = { maxInstances: 10 };

export const manageMembership = functions.runWith(FUNCTION_OPTIONS).https.onRequest(async (req, res) => {
  const boundary = await withRequestBoundary(req, res, {
    route: "membership.manageMembership",
    method: "POST",
    payloadSource: "body",
    schema: MembershipSchema,
    invalidRequestMessage: "Invalid request",
    resolveActorUid: (payload) => payload.userId,
    actorUidField: "userId",
    resolveDeletionUids: (payload) => [payload.userId],
    buildTelemetry: (payload) => ({
      gymId: payload.gymId,
      conversationId: null,
    }),
  });
  if (!boundary) {
    return;
  }

  const db = boundary.db;
  const { gymId, userId, action, targetTier, pauseUntilMs } = boundary.payload as MembershipRequest;
  const lockRef = db.collection("deletion_run_locks").doc(userId);
  const runWithDeletionGuard = async (
    mutation: (tx: admin.firestore.Transaction) => Promise<void> | void,
  ): Promise<boolean> => {
    try {
      await db.runTransaction(async (tx) => {
        const lockSnap = await tx.get(lockRef);
        if (lockSnap.exists && lockHasActiveDeletion(lockSnap.data() ?? {})) {
          throw new Error("deletion_in_progress");
        }
        await mutation(tx);
      });
      return true;
    } catch (error) {
      if (error instanceof Error && error.message === "deletion_in_progress") {
        res.status(409).json({ error: "Account deletion is in progress" });
        return false;
      }
      throw error;
    }
  };
  const memberRef = db.collection("gyms").doc(gymId).collection("members").doc(userId);
  const memberDoc = await memberRef.get();

  if (!memberDoc.exists) {
    res.status(404).json({ error: "Member not found" });
    return;
  }

  const profilePersisted = await runWithDeletionGuard((tx) => {
    tx.set(db.collection("users").doc(userId), {
      gymId,
      gymIds: admin.firestore.FieldValue.arrayUnion(gymId),
    }, { merge: true });
  });
  if (!profilePersisted) {
    return;
  }

  switch (action) {
    case "PAUSE": {
      if (!pauseUntilMs || pauseUntilMs <= Date.now()) {
        res.status(400).json({ error: "pauseUntilMs required for PAUSE action" });
        return;
      }
      const paused = await runWithDeletionGuard((tx) => {
        tx.update(memberRef, { pausedUntilMs: pauseUntilMs });
      });
      if (!paused) {
        return;
      }
      await auditLog({ action: "membership_changed", uid: userId, gymId, metadata: { action: action } });
      res.status(200).json({ status: "PAUSED", pausedUntilMs: pauseUntilMs });
      break;
    }

    case "RESUME": {
      const resumed = await runWithDeletionGuard((tx) => {
        tx.update(memberRef, { pausedUntilMs: admin.firestore.FieldValue.delete() });
      });
      if (!resumed) {
        return;
      }
      await auditLog({ action: "membership_changed", uid: userId, gymId, metadata: { action: action } });
      res.status(200).json({ status: "ACTIVE" });
      break;
    }

    case "RENEW": {
      const memberData = memberDoc.data()!;
      const tier = ((memberData.membershipTier as string) || MembershipTier.BASIC).toLowerCase();
      const amountInPaise = TIER_PRICES_PAISE[tier] ?? TIER_PRICES_PAISE[MembershipTier.BASIC];
      const order = await createOrder(amountInPaise, `renew_${gymId}_${userId}_${Date.now()}`, {
        gymId, userId, action: "RENEW", tier, expectedAmount: String(amountInPaise),
      });
      res.status(200).json({ status: "PAYMENT_REQUIRED", razorpayOrderId: order.id, amount: amountInPaise });
      break;
    }

    case "UPGRADE": {
      const normalizedTier = targetTier?.toLowerCase();
      if (!normalizedTier || !TIER_PRICES_PAISE[normalizedTier]) {
        res.status(400).json({ error: "Valid targetTier required for UPGRADE" });
        return;
      }
      const currentTier = ((memberDoc.data()?.membershipTier as string) || MembershipTier.BASIC).toLowerCase();
      if ((TIER_RANK[normalizedTier] ?? 0) <= (TIER_RANK[currentTier] ?? 0)) {
        res.status(400).json({ error: "targetTier must be higher than current membership tier" });
        return;
      }
      const amountInPaise = TIER_PRICES_PAISE[normalizedTier];
      const order = await createOrder(amountInPaise, `upgrade_${gymId}_${userId}_${Date.now()}`, {
        gymId, userId, action: "UPGRADE", targetTier: normalizedTier, expectedAmount: String(amountInPaise),
      });
      res.status(200).json({ status: "PAYMENT_REQUIRED", razorpayOrderId: order.id, amount: amountInPaise });
      break;
    }

    default:
      res.status(400).json({ error: "Unknown action" });
  }
});
