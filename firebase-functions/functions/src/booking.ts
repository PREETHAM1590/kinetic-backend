import * as functions from "firebase-functions";
import * as admin from "firebase-admin";
import { createOrder } from "./services/razorpay";
import { auditLog } from "./services/audit";
import { lockHasActiveDeletion } from "./services/deletionGuard";
import { withRequestBoundary } from "./middleware/requestBoundary";
import { ServiceDoc, MemberDoc, BookingStatus } from "./types";
import { BookingBoundaryRequest, BookingSchema } from "./contracts/boundary";

const FUNCTION_OPTIONS: functions.RuntimeOptions = { maxInstances: 10 };

export const createBooking = functions.runWith(FUNCTION_OPTIONS).https.onRequest(async (req, res) => {
  const boundary = await withRequestBoundary(req, res, {
    route: "booking.createBooking",
    method: "POST",
    payloadSource: "body",
    schema: BookingSchema,
    invalidRequestMessage: "Invalid request body",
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

  const requestId = boundary.requestId;
  const db = boundary.db;
  const { gymId, userId, serviceId, slotTime, bookingType } = boundary.payload as BookingBoundaryRequest;

  // Validate user membership
  const memberRef = db.collection("gyms").doc(gymId).collection("members").doc(userId);
  const memberDoc = await memberRef.get();
  if (!memberDoc.exists) {
    functions.logger.info("booking_rejected_member_not_found", {
      requestId,
      gymId,
      conversationId: null,
      userId,
    });
    res.status(404).json({ error: "User not found in gym" });
    return;
  }
  const member = memberDoc.data() as MemberDoc;
  const userProfileRef = db.collection("users").doc(userId);
  const writeBookingWithGuard = async (
    bookingRef: admin.firestore.DocumentReference,
    bookingPayload: Record<string, unknown>,
  ): Promise<boolean> => {
    try {
      await db.runTransaction(async (tx) => {
        const lockSnap = await tx.get(db.collection("deletion_run_locks").doc(userId));
        if (lockSnap.exists && lockHasActiveDeletion(lockSnap.data() ?? {})) {
          throw new Error("deletion_in_progress");
        }
        tx.set(userProfileRef, {
          gymId,
          gymIds: admin.firestore.FieldValue.arrayUnion(gymId),
        }, { merge: true });
        tx.set(bookingRef, bookingPayload);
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

  // Check membership is not paused
  if (member.pausedUntilMs && Date.now() < member.pausedUntilMs) {
    res.status(403).json({ error: "Membership is paused" });
    return;
  }

  // Get service details
  const serviceRef = db.collection("gyms").doc(gymId).collection("services").doc(serviceId);
  const serviceDoc = await serviceRef.get();
  if (!serviceDoc.exists) {
    functions.logger.info("booking_rejected_service_not_found", {
      requestId,
      gymId,
      conversationId: null,
      serviceId,
    });
    res.status(404).json({ error: "Service not found" });
    return;
  }
  const service = serviceDoc.data() as ServiceDoc;

  if (!service.isActive) {
    functions.logger.info("booking_rejected_service_inactive", {
      requestId,
      gymId,
      conversationId: null,
      serviceId,
    });
    res.status(400).json({ error: "Service is not active" });
    return;
  }

  if (bookingType !== service.bookingType) {
    functions.logger.info("booking_rejected_booking_type_mismatch", {
      requestId,
      gymId,
      conversationId: null,
      requestedType: bookingType,
      serviceType: service.bookingType,
    });
    res.status(400).json({ error: "bookingType does not match service configuration" });
    return;
  }

  // Check tier access
  const hasTierAccess = service.includedInTiers.includes(member.membershipTier);

  if (service.bookingType === "PREPAID" || !hasTierAccess) {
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
    const persisted = await writeBookingWithGuard(bookingRef, {
      userId,
      serviceId,
      slotTime,
      status: BookingStatus.PENDING,
      bookingType: service.bookingType,
      paymentId: order.id,
      amountPaise: amountInPaise,
      createdAt: Date.now(),
    });
    if (!persisted) {
      return;
    }

    await auditLog({ action: "booking_created", uid: userId, gymId, resourceId: bookingRef.id, resourceType: "booking" });
    functions.logger.info("booking_created_prepaid", {
      requestId,
      gymId,
      conversationId: null,
      bookingId: bookingRef.id,
      status: BookingStatus.PENDING,
    });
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
  const status = service.bookingType === "INSTANT" ? BookingStatus.APPROVED : BookingStatus.PENDING;
  
  const persisted = await writeBookingWithGuard(bookingRef, {
    userId,
    serviceId,
    slotTime,
    bookingType: service.bookingType,
    status,
    paymentId: null,
    createdAt: Date.now(),
  });
  if (!persisted) {
    return;
  }

  await auditLog({ action: "booking_created", uid: userId, gymId, resourceId: bookingRef.id, resourceType: "booking" });
  functions.logger.info("booking_created", {
    requestId,
    gymId,
    conversationId: null,
    bookingId: bookingRef.id,
    status,
  });
  res.status(201).json({ bookingId: bookingRef.id, status });
});
