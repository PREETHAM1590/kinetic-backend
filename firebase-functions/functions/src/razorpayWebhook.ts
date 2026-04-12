import * as functions from "firebase-functions";
import * as admin from "firebase-admin";
import { verifyWebhookSignature } from "./services/razorpay";
import { isDeletionActive, lockHasActiveDeletion } from "./services/deletionGuard";
import {
  acquireWebhookLease,
  markWebhookFailed,
  markWebhookProcessed,
} from "./services/webhookIdempotency";
import { BookingStatus } from "./types";

const FUNCTION_OPTIONS: functions.RuntimeOptions = { maxInstances: 20 };
const WEBHOOK_LEASE_MS = 2 * 60 * 1000;

export const razorpayWebhook = functions.runWith(FUNCTION_OPTIONS).https.onRequest(async (req, res) => {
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

  const payment = event?.payload?.payment?.entity;
  if (
    !payment ||
    typeof payment.id !== "string" ||
    typeof payment.order_id !== "string" ||
    typeof payment.amount !== "number"
  ) {
    res.status(400).json({ error: "Invalid webhook payload" });
    return;
  }
  const paymentId: string = payment.id;
  const db = admin.firestore();
  const deletionStateCache = new Map<string, Promise<boolean>>();
  const isUserDeletionActive = (uid: string): Promise<boolean> => {
    if (!deletionStateCache.has(uid)) {
      deletionStateCache.set(uid, isDeletionActive(db, uid));
    }
    return deletionStateCache.get(uid)!;
  };
  const runWithDeletionGuard = async (
    uid: string,
    mutation: (tx: admin.firestore.Transaction) => Promise<void> | void,
  ): Promise<boolean> => {
    try {
      await db.runTransaction(async (tx) => {
        const lockSnap = await tx.get(db.collection("deletion_run_locks").doc(uid));
        if (lockSnap.exists && lockHasActiveDeletion(lockSnap.data() ?? {})) {
          throw new Error("deletion_in_progress");
        }
        await mutation(tx);
      });
      return true;
    } catch (error) {
      if (error instanceof Error && error.message === "deletion_in_progress") {
        return false;
      }
      throw error;
    }
  };

  // --- Idempotency check ---
  const idempotencyRef = db.collection("webhook_events").doc(paymentId);
  const leaseResult = await acquireWebhookLease(db, idempotencyRef, event.event, WEBHOOK_LEASE_MS);
  if (leaseResult.status === "duplicate") {
    functions.logger.info("webhook_duplicate_suppressed", {
      paymentId,
      attempts: leaseResult.attempts,
      staleRetry: leaseResult.staleRetry,
    });
    res.status(200).json({ received: true, duplicate: true, attempts: leaseResult.attempts });
    return;
  }

  if (leaseResult.staleRetry) {
    functions.logger.info("webhook_retry_from_stale_processing", {
      paymentId,
      attempts: leaseResult.attempts,
    });
  }

  try {
    const { gymId, userId, serviceId } = payment.notes ?? {};

    if (gymId && serviceId) {
      // --- Reconcile: verify booking exists and amount matches ---
      const bookingsRef = db.collection("gyms").doc(gymId).collection("bookings");
      const query = await bookingsRef.where("paymentId", "==", payment.order_id).get();

      await Promise.all(
        query.docs.map(async (doc) => {
          const booking = doc.data();
          const bookingUserId = typeof booking.userId === "string" ? booking.userId : null;
          if (bookingUserId && await isUserDeletionActive(bookingUserId)) {
            functions.logger.info("Webhook skipped booking update during deletion", {
              bookingId: doc.id,
              userId: bookingUserId,
              gymId,
            });
            return;
          }
          if (typeof booking.amountPaise !== "number" || booking.amountPaise !== payment.amount) {
            functions.logger.error("Amount mismatch for booking", {
              bookingId: doc.id,
              expected: booking.amountPaise,
              received: payment.amount,
            });
            return;
          }
          const nextStatus = booking.bookingType === "APPROVAL"
            ? BookingStatus.PENDING
            : BookingStatus.APPROVED;
          const lockUid = bookingUserId ?? (typeof userId === "string" ? userId : null);
          if (!lockUid) {
            await doc.ref.update({
              status: nextStatus,
              paidAt: Date.now(),
              razorpayPaymentId: paymentId,
            });
            return;
          }
          const bookingUpdated = await runWithDeletionGuard(lockUid, (tx) => {
            tx.update(doc.ref, {
              status: nextStatus,
              paidAt: Date.now(),
              razorpayPaymentId: paymentId,
            });
          });
          if (!bookingUpdated) {
            functions.logger.info("Webhook skipped booking transaction due active deletion", {
              bookingId: doc.id,
              userId: lockUid,
              gymId,
            });
          }
        })
      );
    }

    if (payment.notes?.action === "RENEW" && gymId && userId) {
      const expectedAmount = Number(payment.notes?.expectedAmount);
      if (!Number.isFinite(expectedAmount) || payment.amount !== expectedAmount) {
        functions.logger.error("Membership renewal amount mismatch", {
          userId,
          gymId,
          paymentId,
          expected: payment.notes?.expectedAmount,
          received: payment.amount,
        });
      } else if (await isUserDeletionActive(userId)) {
        functions.logger.info("Webhook skipped membership renewal during deletion", {
          userId,
          gymId,
          paymentId,
        });
      } else {
        const memberRef = db.collection("gyms").doc(gymId).collection("members").doc(userId);
        const renewed = await runWithDeletionGuard(userId, (tx) => {
          tx.update(memberRef, {
            membershipRenewedAt: Date.now(),
            pausedUntilMs: admin.firestore.FieldValue.delete(),
          });
        });
        if (!renewed) {
          functions.logger.info("Webhook skipped membership renewal transaction due active deletion", {
            userId,
            gymId,
            paymentId,
          });
        }
      }
    }

    if (payment.notes?.action === "UPGRADE" && gymId && userId && payment.notes?.targetTier) {
      const targetTier = String(payment.notes.targetTier).toLowerCase();
      const expectedAmount = Number(payment.notes?.expectedAmount);
      if (!Number.isFinite(expectedAmount) || payment.amount !== expectedAmount) {
        functions.logger.error("Membership upgrade amount mismatch", {
          userId,
          gymId,
          paymentId,
          targetTier,
          expected: payment.notes?.expectedAmount,
          received: payment.amount,
        });
      } else if (await isUserDeletionActive(userId)) {
        functions.logger.info("Webhook skipped membership upgrade during deletion", {
          userId,
          gymId,
          paymentId,
          targetTier,
        });
      } else {
        const memberRef = db.collection("gyms").doc(gymId).collection("members").doc(userId);
        const upgraded = await runWithDeletionGuard(userId, (tx) => {
          tx.update(memberRef, {
            membershipTier: targetTier,
            upgradedAt: Date.now(),
          });
        });
        if (!upgraded) {
          functions.logger.info("Webhook skipped membership upgrade transaction due active deletion", {
            userId,
            gymId,
            paymentId,
            targetTier,
          });
        }
      }
    }

    await markWebhookProcessed(idempotencyRef, event.event);
    res.status(200).json({ received: true });
  } catch (error) {
    const errorMessage = error instanceof Error ? error.message : "unknown_error";
    await markWebhookFailed(idempotencyRef, event.event, errorMessage);
    functions.logger.error("Webhook processing failed", { paymentId, error });
    res.status(500).json({ error: "Webhook processing failed" });
  }
});
