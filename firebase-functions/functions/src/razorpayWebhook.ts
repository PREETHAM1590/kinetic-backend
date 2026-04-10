import * as functions from "firebase-functions";
import * as admin from "firebase-admin";
import { verifyWebhookSignature } from "./services/razorpay";
import { BookingStatus } from "./types";

export const razorpayWebhook = functions.https.onRequest(async (req, res) => {
  if (req.method !== "POST") {
    res.status(405).json({ error: "Method not allowed" });
    return;
  }

  const signature = req.headers["x-razorpay-signature"] as string;
  if (!signature) {
    res.status(400).json({ error: "Missing webhook signature" });
    return;
  }

  const rawBody = (req as any).rawBody?.toString("utf8") ?? JSON.stringify(req.body);
  const isValid = verifyWebhookSignature(rawBody, signature);
  if (!isValid) {
    res.status(401).json({ error: "Invalid webhook signature" });
    return;
  }

  const event = req.body;
  if (event.event !== "payment.captured") {
    res.status(200).json({ received: true });
    return;
  }

  const payment = event.payload.payment.entity;
  const paymentId: string = payment.id;
  const db = admin.firestore();

  // --- Idempotency check ---
  const idempotencyRef = db.collection("webhook_events").doc(paymentId);
  const alreadyProcessed = await db.runTransaction(async (tx) => {
    const snap = await tx.get(idempotencyRef);
    if (snap.exists) return true;
    tx.set(idempotencyRef, {
      event: event.event,
      processedAt: Date.now(),
    });
    return false;
  });
  if (alreadyProcessed) {
    res.status(200).json({ received: true, duplicate: true });
    return;
  }

  const { gymId, userId, serviceId } = payment.notes ?? {};

  if (gymId && serviceId) {
    // --- Reconcile: verify booking exists and amount matches ---
    const bookingsRef = db.collection("gyms").doc(gymId).collection("bookings");
    const query = await bookingsRef.where("paymentId", "==", payment.order_id).get();

    await Promise.all(
      query.docs.map(async (doc) => {
        const booking = doc.data();
        // Verify expected amount matches what Razorpay reports (in paise)
        if (booking.amountPaise && booking.amountPaise !== payment.amount) {
          functions.logger.error("Amount mismatch for booking", {
            bookingId: doc.id,
            expected: booking.amountPaise,
            received: payment.amount,
          });
          return; // Skip — do not update state on amount mismatch
        }
        await doc.ref.update({
          status: BookingStatus.APPROVED,
          paidAt: Date.now(),
          razorpayPaymentId: paymentId,
        });
      })
    );
  }

  if (payment.notes?.action === "RENEW" && gymId && userId) {
    const memberRef = db.collection("gyms").doc(gymId).collection("members").doc(userId);
    await memberRef.update({
      membershipRenewedAt: Date.now(),
      pausedUntilMs: admin.firestore.FieldValue.delete(),
    });
  }

  if (payment.notes?.action === "UPGRADE" && gymId && userId && payment.notes?.targetTier) {
    const memberRef = db.collection("gyms").doc(gymId).collection("members").doc(userId);
    await memberRef.update({
      membershipTier: payment.notes.targetTier,
      upgradedAt: Date.now(),
    });
  }

  res.status(200).json({ received: true });
});
