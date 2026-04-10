import * as functions from "firebase-functions";
import * as admin from "firebase-admin";
import { verifyWebhookSignature } from "./services/razorpay";
import { BookingStatus } from "./types";

export const razorpayWebhook = functions.https.onRequest(async (req, res) => {
  if (req.method !== "POST") {
    res.status(405).json({ error: "Method not allowed" });
    return;
  }

  // Verify HMAC-SHA256 signature
  const signature = req.headers["x-razorpay-signature"] as string;
  if (!signature) {
    res.status(400).json({ error: "Missing webhook signature" });
    return;
  }

  // Use raw request bytes preserved by Firebase Functions — JSON.stringify reorders
  // keys and alters formatting vs the wire bytes, which breaks HMAC verification.
  const rawBody = (req as any).rawBody?.toString("utf8") ?? JSON.stringify(req.body);
  const isValid = verifyWebhookSignature(rawBody, signature);
  
  if (!isValid) {
    res.status(401).json({ error: "Invalid webhook signature" });
    return;
  }

  const event = req.body;
  const db = admin.firestore();

  if (event.event === "payment.captured") {
    const payment = event.payload.payment.entity;
    const { gymId, userId, serviceId, slotTime } = payment.notes;

    if (gymId && serviceId) {
      // Update booking status
      const bookingsRef = db.collection("gyms").doc(gymId).collection("bookings");
      const query = await bookingsRef.where("paymentId", "==", payment.order_id).get();
      
      await Promise.all(
        query.docs.map((doc) =>
          doc.ref.update({
            status: BookingStatus.APPROVED,
            paidAt: Date.now(),
            razorpayPaymentId: payment.id,
          })
        )
      );
    }

    // Handle membership renewal
    if (payment.notes.action === "RENEW" && gymId && userId) {
      const memberRef = db.collection("gyms").doc(gymId).collection("members").doc(userId);
      await memberRef.update({
        membershipRenewedAt: Date.now(),
        pausedUntilMs: admin.firestore.FieldValue.delete(),
      });
    }

    // Handle membership upgrade
    if (payment.notes.action === "UPGRADE" && gymId && userId && payment.notes.targetTier) {
      const memberRef = db.collection("gyms").doc(gymId).collection("members").doc(userId);
      await memberRef.update({
        membershipTier: payment.notes.targetTier,
        upgradedAt: Date.now(),
      });
    }
  }

  res.status(200).json({ received: true });
});
