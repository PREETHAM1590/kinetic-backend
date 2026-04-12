import * as admin from "firebase-admin";

const WEBHOOK_EVENT_TTL_MS = 90 * 24 * 60 * 60 * 1000;

export interface WebhookLeaseResult {
  status: "acquired" | "duplicate";
  attempts: number;
  staleRetry: boolean;
}

interface StoredWebhookEvent {
  status?: string;
  attempts?: number;
  processingStartedAt?: number;
  leaseUntil?: number;
}

function isActiveLease(record: StoredWebhookEvent, nowMs: number): boolean {
  if (record.status !== "processing") {
    return false;
  }
  return typeof record.leaseUntil === "number" && record.leaseUntil > nowMs;
}

export async function acquireWebhookLease(
  db: admin.firestore.Firestore,
  idempotencyRef: admin.firestore.DocumentReference,
  eventName: string,
  leaseMs: number,
): Promise<WebhookLeaseResult> {
  return db.runTransaction(async (tx) => {
    const nowMs = Date.now();
    const leaseUntil = nowMs + leaseMs;

    const snap = await tx.get(idempotencyRef);
    const record = (snap.exists ? (snap.data() as StoredWebhookEvent) : {}) ?? {};

    if (snap.exists && record.status === "processed") {
      return {
        status: "duplicate",
        attempts: Number(record.attempts ?? 1),
        staleRetry: false,
      };
    }

    if (snap.exists && isActiveLease(record, nowMs)) {
      return {
        status: "duplicate",
        attempts: Number(record.attempts ?? 1),
        staleRetry: false,
      };
    }

    const nextAttempts = Number(record.attempts ?? 0) + 1;
    tx.set(idempotencyRef, {
      event: eventName,
      status: "processing",
      attempts: nextAttempts,
      processingStartedAt: nowMs,
      leaseUntil,
      updatedAt: nowMs,
      expiresAt: admin.firestore.Timestamp.fromMillis(nowMs + WEBHOOK_EVENT_TTL_MS),
    }, { merge: true });

    return {
      status: "acquired",
      attempts: nextAttempts,
      staleRetry: snap.exists && record.status === "processing",
    };
  });
}

export async function markWebhookProcessed(
  idempotencyRef: admin.firestore.DocumentReference,
  eventName: string,
): Promise<void> {
  const nowMs = Date.now();
  await idempotencyRef.set({
    event: eventName,
    status: "processed",
    processedAt: nowMs,
    updatedAt: nowMs,
    leaseUntil: null,
    expiresAt: admin.firestore.Timestamp.fromMillis(nowMs + WEBHOOK_EVENT_TTL_MS),
  }, { merge: true });
}

export async function markWebhookFailed(
  idempotencyRef: admin.firestore.DocumentReference,
  eventName: string,
  errorMessage: string,
): Promise<void> {
  const nowMs = Date.now();
  await idempotencyRef.set({
    event: eventName,
    status: "failed",
    failedAt: nowMs,
    errorMessage,
    updatedAt: nowMs,
    leaseUntil: null,
    expiresAt: admin.firestore.Timestamp.fromMillis(nowMs + WEBHOOK_EVENT_TTL_MS),
  }, { merge: true });
}
