import * as functions from "firebase-functions";
import * as admin from "firebase-admin";
import { z } from "zod";
import { createOrder } from "./services/razorpay";
import { auditLog } from "./services/audit";
import { BookingRequest, ServiceDoc, MemberDoc, BookingStatus } from "./types";

const BookingSchema = z.object({
  gymId: z.string().min(1),
  userId: z.string().min(1),
  serviceId: z.string().min(1),
  slotTime: z.number().int().positive(),
  bookingType: z.enum(["INSTANT", "APPROVAL", "PREPAID"]),
});

export const createBooking = functions.https.onRequest(async (req, res) => {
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

  const parsed = BookingSchema.safeParse(req.body);
  if (!parsed.success) {
    res.status(400).json({ error: "Invalid request body", details: parsed.error.issues });
    return;
  }

  const { gymId, userId, serviceId, slotTime, bookingType } = parsed.data as BookingRequest;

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
  const member = memberDoc.data() as MemberDoc;

  // Ensure user profile accumulates all gymIds for reliable GDPR erasure lookup.
  // arrayUnion keeps history even if user belongs to multiple gyms over time.
  await db.collection("users").doc(userId).set(
    { gymId, gymIds: admin.firestore.FieldValue.arrayUnion(gymId) },
    { merge: true }
  );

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
  const service = serviceDoc.data() as ServiceDoc;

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
    const order = await createOrder(amountInPaise, receiptId, {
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
      status: BookingStatus.PENDING,
      paymentId: order.id,
      amountPaise: amountInPaise,
      createdAt: Date.now(),
    });

    await auditLog({ action: "booking_created", uid: userId, gymId, resourceId: bookingRef.id, resourceType: "booking" });
    res.status(200).json({
      bookingId: bookingRef.id,
      status: BookingStatus.PENDING,
      razorpayOrderId: order.id,
      amount: amountInPaise,
      currency: "INR",
    });
    return;
  }

  // INSTANT or APPROVAL booking
  const bookingRef = db.collection("gyms").doc(gymId).collection("bookings").doc();
  const status = bookingType === "INSTANT" ? BookingStatus.APPROVED : BookingStatus.PENDING;
  
  await bookingRef.set({
    userId,
    serviceId,
    slotTime,
    status,
    paymentId: null,
    createdAt: Date.now(),
  });

  await auditLog({ action: "booking_created", uid: userId, gymId, resourceId: bookingRef.id, resourceType: "booking" });
  res.status(201).json({ bookingId: bookingRef.id, status });
});
