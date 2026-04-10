"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || (function () {
    var ownKeys = function(o) {
        ownKeys = Object.getOwnPropertyNames || function (o) {
            var ar = [];
            for (var k in o) if (Object.prototype.hasOwnProperty.call(o, k)) ar[ar.length] = k;
            return ar;
        };
        return ownKeys(o);
    };
    return function (mod) {
        if (mod && mod.__esModule) return mod;
        var result = {};
        if (mod != null) for (var k = ownKeys(mod), i = 0; i < k.length; i++) if (k[i] !== "default") __createBinding(result, mod, k[i]);
        __setModuleDefault(result, mod);
        return result;
    };
})();
Object.defineProperty(exports, "__esModule", { value: true });
exports.razorpayWebhook = void 0;
const functions = __importStar(require("firebase-functions"));
const admin = __importStar(require("firebase-admin"));
const razorpay_1 = require("./services/razorpay");
const types_1 = require("./types");
exports.razorpayWebhook = functions.https.onRequest(async (req, res) => {
    var _a, _b, _c, _d, _e, _f;
    if (req.method !== "POST") {
        res.status(405).json({ error: "Method not allowed" });
        return;
    }
    const signature = req.headers["x-razorpay-signature"];
    if (!signature) {
        res.status(400).json({ error: "Missing webhook signature" });
        return;
    }
    const rawBody = (_b = (_a = req.rawBody) === null || _a === void 0 ? void 0 : _a.toString("utf8")) !== null && _b !== void 0 ? _b : JSON.stringify(req.body);
    const isValid = (0, razorpay_1.verifyWebhookSignature)(rawBody, signature);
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
    const paymentId = payment.id;
    const db = admin.firestore();
    // --- Idempotency check ---
    const idempotencyRef = db.collection("webhook_events").doc(paymentId);
    const alreadyProcessed = await db.runTransaction(async (tx) => {
        const snap = await tx.get(idempotencyRef);
        if (snap.exists)
            return true;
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
    const { gymId, userId, serviceId } = (_c = payment.notes) !== null && _c !== void 0 ? _c : {};
    if (gymId && serviceId) {
        // --- Reconcile: verify booking exists and amount matches ---
        const bookingsRef = db.collection("gyms").doc(gymId).collection("bookings");
        const query = await bookingsRef.where("paymentId", "==", payment.order_id).get();
        await Promise.all(query.docs.map(async (doc) => {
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
                status: types_1.BookingStatus.APPROVED,
                paidAt: Date.now(),
                razorpayPaymentId: paymentId,
            });
        }));
    }
    if (((_d = payment.notes) === null || _d === void 0 ? void 0 : _d.action) === "RENEW" && gymId && userId) {
        const memberRef = db.collection("gyms").doc(gymId).collection("members").doc(userId);
        await memberRef.update({
            membershipRenewedAt: Date.now(),
            pausedUntilMs: admin.firestore.FieldValue.delete(),
        });
    }
    if (((_e = payment.notes) === null || _e === void 0 ? void 0 : _e.action) === "UPGRADE" && gymId && userId && ((_f = payment.notes) === null || _f === void 0 ? void 0 : _f.targetTier)) {
        const memberRef = db.collection("gyms").doc(gymId).collection("members").doc(userId);
        await memberRef.update({
            membershipTier: payment.notes.targetTier,
            upgradedAt: Date.now(),
        });
    }
    res.status(200).json({ received: true });
});
//# sourceMappingURL=razorpayWebhook.js.map