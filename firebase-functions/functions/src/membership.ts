import * as functions from "firebase-functions";
import * as admin from "firebase-admin";
import { z } from "zod";
import { createOrder } from "./services/razorpay";
import { auditLog } from "./services/audit";
import { MembershipRequest, MembershipTier } from "./types";

const MembershipSchema = z.object({
  gymId: z.string().min(1),
  userId: z.string().min(1),
  action: z.enum(["PAUSE", "RESUME", "RENEW", "UPGRADE"]),
  targetTier: z.string().optional(),
  pauseUntilMs: z.number().optional(),
});

const TIER_PRICES_PAISE: Record<string, number> = {
  [MembershipTier.BASIC]: 49900,
  [MembershipTier.STANDARD]: 99900,
  [MembershipTier.PREMIUM]: 149900,
  [MembershipTier.ELITE]: 199900,
};

export const manageMembership = functions.https.onRequest(async (req, res) => {
  if (req.method !== "POST") {
    res.status(405).json({ error: "Method not allowed" });
    return;
  }

  // Verify Firebase ID token
  const authHeader = req.headers.authorization;
  if (!authHeader?.startsWith("Bearer ")) {
    res.status(401).json({ error: "Missing authorization token" });
    return;
  }
  let decodedToken: admin.auth.DecodedIdToken;
  try {
    decodedToken = await admin.auth().verifyIdToken(authHeader.split("Bearer ")[1]);
  } catch {
    res.status(401).json({ error: "Invalid or expired token" });
    return;
  }

  const parsed = MembershipSchema.safeParse(req.body);
  if (!parsed.success) {
    res.status(400).json({ error: "Invalid request", details: parsed.error.issues });
    return;
  }

  const { gymId, userId, action, targetTier, pauseUntilMs } = parsed.data as MembershipRequest;

  // Enforce token UID matches userId
  if (decodedToken.uid !== userId) {
    res.status(403).json({ error: "Token does not match userId" });
    return;
  }

  const db = admin.firestore();
  const memberRef = db.collection("gyms").doc(gymId).collection("members").doc(userId);
  const memberDoc = await memberRef.get();

  if (!memberDoc.exists) {
    res.status(404).json({ error: "Member not found" });
    return;
  }

  switch (action) {
    case "PAUSE": {
      if (!pauseUntilMs) {
        res.status(400).json({ error: "pauseUntilMs required for PAUSE action" });
        return;
      }
      await memberRef.update({ pausedUntilMs: pauseUntilMs });
      await auditLog({ action: "membership_changed", uid: userId, gymId, metadata: { action: action } });
      res.status(200).json({ status: "PAUSED", pausedUntilMs: pauseUntilMs });
      break;
    }

    case "RESUME": {
      await memberRef.update({ pausedUntilMs: admin.firestore.FieldValue.delete() });
      await auditLog({ action: "membership_changed", uid: userId, gymId, metadata: { action: action } });
      res.status(200).json({ status: "ACTIVE" });
      break;
    }

    case "RENEW": {
      const memberData = memberDoc.data()!;
      const tier = ((memberData.membershipTier as string) || MembershipTier.BASIC).toLowerCase();
      const amountInPaise = TIER_PRICES_PAISE[tier] ?? TIER_PRICES_PAISE[MembershipTier.BASIC];
      const order = await createOrder(amountInPaise, `renew_${gymId}_${userId}_${Date.now()}`, {
        gymId, userId, action: "RENEW", tier,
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
      const amountInPaise = TIER_PRICES_PAISE[normalizedTier];
      const order = await createOrder(amountInPaise, `upgrade_${gymId}_${userId}_${Date.now()}`, {
        gymId, userId, action: "UPGRADE", targetTier: normalizedTier,
      });
      res.status(200).json({ status: "PAYMENT_REQUIRED", razorpayOrderId: order.id, amount: amountInPaise });
      break;
    }

    default:
      res.status(400).json({ error: "Unknown action" });
  }
});
