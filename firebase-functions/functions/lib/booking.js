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
exports.createBooking = void 0;
const functions = __importStar(require("firebase-functions"));
const admin = __importStar(require("firebase-admin"));
const zod_1 = require("zod");
const razorpay_1 = require("./services/razorpay");
const audit_1 = require("./services/audit");
const types_1 = require("./types");
const BookingSchema = zod_1.z.object({
    gymId: zod_1.z.string().min(1),
    userId: zod_1.z.string().min(1),
    serviceId: zod_1.z.string().min(1),
    slotTime: zod_1.z.number().int().positive(),
    bookingType: zod_1.z.enum(["INSTANT", "APPROVAL", "PREPAID"]),
});
exports.createBooking = functions.https.onRequest(async (req, res) => {
    if (req.method !== "POST") {
        res.status(405).json({ error: "Method not allowed" });
        return;
    }
    // Verify Firebase ID token
    const authHeader = req.headers.authorization;
    if (!(authHeader === null || authHeader === void 0 ? void 0 : authHeader.startsWith("Bearer "))) {
        res.status(401).json({ error: "Missing authorization token" });
        return;
    }
    let decodedToken;
    try {
        decodedToken = await admin.auth().verifyIdToken(authHeader.split("Bearer ")[1]);
    }
    catch {
        res.status(401).json({ error: "Invalid or expired token" });
        return;
    }
    const parsed = BookingSchema.safeParse(req.body);
    if (!parsed.success) {
        res.status(400).json({ error: "Invalid request body", details: parsed.error.issues });
        return;
    }
    const { gymId, userId, serviceId, slotTime, bookingType } = parsed.data;
    // Enforce token UID matches the userId being booked
    if (decodedToken.uid !== userId) {
        res.status(403).json({ error: "Token does not match userId" });
        return;
    }
    const db = admin.firestore();
    // Validate user membership
    const memberRef = db.collection("gyms").doc(gymId).collection("members").doc(userId);
    const memberDoc = await memberRef.get();
    if (!memberDoc.exists) {
        res.status(404).json({ error: "User not found in gym" });
        return;
    }
    const member = memberDoc.data();
    // Ensure user profile accumulates all gymIds for reliable GDPR erasure lookup.
    // arrayUnion keeps history even if user belongs to multiple gyms over time.
    await db.collection("users").doc(userId).set({ gymId, gymIds: admin.firestore.FieldValue.arrayUnion(gymId) }, { merge: true });
    // Check membership is not paused
    if (member.pausedUntilMs && Date.now() < member.pausedUntilMs) {
        res.status(403).json({ error: "Membership is paused" });
        return;
    }
    // Get service details
    const serviceRef = db.collection("gyms").doc(gymId).collection("services").doc(serviceId);
    const serviceDoc = await serviceRef.get();
    if (!serviceDoc.exists) {
        res.status(404).json({ error: "Service not found" });
        return;
    }
    const service = serviceDoc.data();
    if (!service.isActive) {
        res.status(400).json({ error: "Service is not active" });
        return;
    }
    // Check tier access
    const hasTierAccess = service.includedInTiers.includes(member.membershipTier);
    if (bookingType === "PREPAID" || !hasTierAccess) {
        // Create Razorpay order
        const amountInPaise = service.payPerUsePrice * 100;
        const receiptId = `booking_${gymId}_${userId}_${Date.now()}`;
        const order = await (0, razorpay_1.createOrder)(amountInPaise, receiptId, {
            gymId,
            userId,
            serviceId,
            slotTime: String(slotTime),
        });
        // Create pending booking
        const bookingRef = db.collection("gyms").doc(gymId).collection("bookings").doc();
        await bookingRef.set({
            userId,
            serviceId,
            slotTime,
            status: types_1.BookingStatus.PENDING,
            paymentId: order.id,
            createdAt: Date.now(),
        });
        await (0, audit_1.auditLog)({ action: "booking_created", uid: userId, gymId, resourceId: bookingRef.id, resourceType: "booking" });
        res.status(200).json({
            bookingId: bookingRef.id,
            status: types_1.BookingStatus.PENDING,
            razorpayOrderId: order.id,
            amount: amountInPaise,
            currency: "INR",
        });
        return;
    }
    // INSTANT or APPROVAL booking
    const bookingRef = db.collection("gyms").doc(gymId).collection("bookings").doc();
    const status = bookingType === "INSTANT" ? types_1.BookingStatus.APPROVED : types_1.BookingStatus.PENDING;
    await bookingRef.set({
        userId,
        serviceId,
        slotTime,
        status,
        paymentId: null,
        createdAt: Date.now(),
    });
    await (0, audit_1.auditLog)({ action: "booking_created", uid: userId, gymId, resourceId: bookingRef.id, resourceType: "booking" });
    res.status(201).json({ bookingId: bookingRef.id, status });
});
//# sourceMappingURL=booking.js.map