/**
 * Unit tests for razorpayWebhook HTTP function.
 * Tests: signature verification, idempotency, amount reconciliation,
 * RENEW and UPGRADE membership updates.
 */
import * as crypto from "crypto";

// ────────────────────────────────────────────────────────────────────────────
// Helpers
// ────────────────────────────────────────────────────────────────────────────

function makeSignature(body: string, secret = "test-webhook-secret"): string {
  return crypto.createHmac("sha256", secret).update(body).digest("hex");
}

// ────────────────────────────────────────────────────────────────────────────
// Mock state
// ────────────────────────────────────────────────────────────────────────────

process.env.RAZORPAY_WEBHOOK_SECRET = "test-webhook-secret";

let webhookEventRecord: Record<string, unknown> | null = null;
const mockMemberUpdate = jest.fn().mockResolvedValue(undefined);
const mockBookingUpdate = jest.fn().mockResolvedValue(undefined);
const mockTransactionSet = jest.fn();

// Configurable booking docs for reconciliation tests
let mockBookingDocs: Array<{
  id: string;
  data: () => Record<string, unknown>;
  ref: { update: jest.Mock };
}> = [];

// Build a Firestore mock that supports the full chain:
// db.collection(c).doc(d).collection(c2).doc(d2).update(...)  ← members
// db.collection(c).doc(d).collection(c2).where(...).get()     ← bookings
// db.collection("webhook_events").doc(id)                     ← idempotency
// db.runTransaction(...)
const mockDb: any = {
  runTransaction: jest.fn().mockImplementation(async (fn: Function) => {
    const tx = {
      get: jest.fn().mockImplementation(async (docRef: { path?: string }) => {
        if (docRef.path?.startsWith("webhook_events/")) {
          return {
            exists: webhookEventRecord !== null,
            data: () => webhookEventRecord ?? {},
          };
        }
        return { exists: false, data: () => ({}) };
      }),
      set: mockTransactionSet,
      update: jest.fn().mockImplementation((docRef: { update: jest.Mock }, value: Record<string, unknown>) =>
        docRef.update(value)),
    };
    return fn(tx);
  }),
  collection: jest.fn((col: string) => {
    const colMock: any = {
      doc: jest.fn((_id: string) => {
        const docMock: any = {
          path: `${col}/${_id}`,
          get: jest.fn().mockResolvedValue({ exists: false }),
          update: mockMemberUpdate,
          set: jest.fn().mockResolvedValue(undefined),
          delete: jest.fn().mockResolvedValue(undefined),
          // Support chaining: .doc().collection().doc().update()
          collection: jest.fn((_col2: string) => ({
            doc: jest.fn((_id2: string) => ({
              get: jest.fn().mockResolvedValue({
                exists: true,
                data: () => ({ membershipTier: "standard" }),
              }),
              update: mockMemberUpdate,
            })),
            where: jest.fn(() => ({
              get: jest.fn().mockResolvedValue({ docs: mockBookingDocs }),
            })),
          })),
        };
        return docMock;
      }),
    };
    return colMock;
  }),
};

// admin.firestore must be callable with FieldValue as a property
const mockFirestoreFn: any = jest.fn(() => mockDb);
mockFirestoreFn.FieldValue = {
  delete: jest.fn(() => "__DELETE__"),
  arrayUnion: jest.fn((...args: any[]) => args),
};

mockFirestoreFn.Timestamp = {
  fromMillis: jest.fn((ms: number) => ms),
};

jest.mock("firebase-admin", () => ({
  apps: [],
  initializeApp: jest.fn(),
  firestore: mockFirestoreFn,
}));

jest.mock("firebase-functions", () => ({
  runWith: () => ({
    https: {
      onRequest: (fn: Function) => fn,
      onCall: (fn: Function) => fn,
    },
  }),
  https: {
    onRequest: (fn: Function) => fn,
  },
  logger: { error: jest.fn(), info: jest.fn() },
}));

jest.mock("../src/services/razorpay", () => ({
  verifyWebhookSignature: jest.fn((body: string, sig: string): boolean => {
    const expected = makeSignature(body);
    try {
      return crypto.timingSafeEqual(
        Buffer.from(expected, "hex"),
        Buffer.from(sig, "hex")
      );
    } catch {
      return false;
    }
  }),
  createOrder: jest.fn(),
}));

// ────────────────────────────────────────────────────────────────────────────
// req/res factory
// ────────────────────────────────────────────────────────────────────────────

function makeEvent(overrides: {
  event?: string;
  payment?: Partial<Record<string, unknown>>;
} = {}) {
  const payment: Record<string, unknown> = {
    id: "pay_test123",
    order_id: "order_test123",
    amount: 99900,
    notes: { gymId: "gym1", userId: "user1", serviceId: "svc1" },
    ...overrides.payment,
  };
  return {
    event: overrides.event ?? "payment.captured",
    payload: { payment: { entity: payment } },
  };
}

function makeReq(body: object, sigOverride?: string) {
  const bodyStr = JSON.stringify(body);
  const sig = sigOverride ?? makeSignature(bodyStr);
  return {
    method: "POST",
    headers: { "x-razorpay-signature": sig },
    body,
    rawBody: Buffer.from(bodyStr),
  };
}

function makeRes() {
  const res: any = { _status: 0, _body: null as unknown };
  res.status = jest.fn().mockImplementation((code: number) => { res._status = code; return res; });
  res.json = jest.fn().mockImplementation((b: unknown) => { res._body = b; return res; });
  return res;
}

// ────────────────────────────────────────────────────────────────────────────
// Tests
// ────────────────────────────────────────────────────────────────────────────

describe("razorpayWebhook", () => {
  let razorpayWebhook: Function;

  beforeEach(() => {
    jest.clearAllMocks();
    webhookEventRecord = null;
    mockBookingDocs = [];
    // Reset the runTransaction mock (clearAllMocks resets call counts but not impl)
    mockDb.runTransaction.mockImplementation(async (fn: Function) => {
      const tx = {
        get: jest.fn().mockImplementation(async (docRef: { path?: string }) => {
          if (docRef.path?.startsWith("webhook_events/")) {
            return {
              exists: webhookEventRecord !== null,
              data: () => webhookEventRecord ?? {},
            };
          }
          return { exists: false, data: () => ({}) };
        }),
        set: mockTransactionSet,
        update: jest.fn().mockImplementation((docRef: { update: jest.Mock }, value: Record<string, unknown>) =>
          docRef.update(value)),
      };
      return fn(tx);
    });
    razorpayWebhook = require("../src/razorpayWebhook").razorpayWebhook;
  });

  // ── Method guard ──────────────────────────────────────────────────────────

  test("returns 405 for GET requests", async () => {
    const res = makeRes();
    await razorpayWebhook({ method: "GET", headers: {}, body: {} }, res);
    expect(res._status).toBe(405);
  });

  // ── Signature guard ───────────────────────────────────────────────────────

  test("returns 400 when x-razorpay-signature header is missing", async () => {
    const res = makeRes();
    await razorpayWebhook({ method: "POST", headers: {}, body: {} }, res);
    expect(res._status).toBe(400);
  });

  test("returns 401 when signature is invalid", async () => {
    const body = makeEvent();
    const res = makeRes();
    // bad-signature is too short for timingSafeEqual → verifyWebhookSignature returns false
    await razorpayWebhook(makeReq(body, "a".repeat(64)), res);
    expect(res._status).toBe(401);
  });

  // ── Non-captured events ───────────────────────────────────────────────────

  test("returns 200 received:true for non-payment.captured events without Firestore", async () => {
    const body = makeEvent({ event: "payment.failed" });
    const res = makeRes();
    await razorpayWebhook(makeReq(body), res);
    expect(res._status).toBe(200);
    expect(res._body).toMatchObject({ received: true });
    expect(mockDb.runTransaction).not.toHaveBeenCalled();
  });

  // ── Idempotency ───────────────────────────────────────────────────────────

  test("processes new payment.captured event (not seen before)", async () => {
    webhookEventRecord = null;
    mockDb.runTransaction.mockImplementation(async (fn: Function) => {
      const tx = {
        get: jest.fn().mockImplementation(async (docRef: { path?: string }) => {
          if (docRef.path?.startsWith("webhook_events/")) {
            return {
              exists: webhookEventRecord !== null,
              data: () => webhookEventRecord ?? {},
            };
          }
          return { exists: false, data: () => ({}) };
        }),
        set: mockTransactionSet,
        update: jest.fn().mockImplementation((docRef: { update: jest.Mock }, value: Record<string, unknown>) =>
          docRef.update(value)),
      };
      return fn(tx);
    });
    const body = makeEvent();
    const res = makeRes();
    await razorpayWebhook(makeReq(body), res);
    expect(res._status).toBe(200);
    expect(res._body).not.toHaveProperty("duplicate");
  });

  test("returns duplicate:true and skips processing for already-seen paymentId", async () => {
    webhookEventRecord = {
      status: "processed",
      attempts: 2,
    };
    mockBookingDocs = [{
      id: "booking1",
      data: () => ({ amountPaise: 99900, paymentId: "order_test123" }),
      ref: { update: mockBookingUpdate },
    }];
    mockDb.runTransaction.mockImplementation(async (fn: Function) => {
      const tx = {
        get: jest.fn().mockImplementation(async (docRef: { path?: string }) => {
          if (docRef.path?.startsWith("webhook_events/")) {
            return {
              exists: webhookEventRecord !== null,
              data: () => webhookEventRecord ?? {},
            };
          }
          return { exists: false, data: () => ({}) };
        }),
        set: mockTransactionSet,
        update: jest.fn().mockImplementation((docRef: { update: jest.Mock }, value: Record<string, unknown>) =>
          docRef.update(value)),
      };
      return fn(tx);
    });
    const body = makeEvent();
    const res = makeRes();
    await razorpayWebhook(makeReq(body), res);
    expect(res._status).toBe(200);
    expect(res._body).toMatchObject({ received: true, duplicate: true, attempts: 2 });
    expect(mockMemberUpdate).not.toHaveBeenCalled();
    expect(mockBookingUpdate).not.toHaveBeenCalled();
  });

  test("retries stale processing records instead of dropping event permanently", async () => {
    webhookEventRecord = {
      status: "processing",
      attempts: 1,
      leaseUntil: Date.now() - 1000,
      processingStartedAt: Date.now() - 5000,
    };
    const body = makeEvent({
      payment: { id: "pay_stale", order_id: "order_test123", amount: 99900, notes: { gymId: "gym1", serviceId: "svc1" } },
    });
    const res = makeRes();

    await razorpayWebhook(makeReq(body), res);

    expect(res._status).toBe(200);
    expect(res._body).toEqual(expect.objectContaining({ received: true }));
    expect(res._body).not.toHaveProperty("duplicate");
  });

  // ── Amount reconciliation ─────────────────────────────────────────────────

  test("skips booking update when reported amount mismatches stored amountPaise", async () => {
    const bookingUpdateFn = jest.fn().mockResolvedValue(undefined);
    mockBookingDocs = [{
      id: "booking1",
      data: () => ({ amountPaise: 49900, paymentId: "order_test123" }),
      ref: { update: bookingUpdateFn },
    }];
    // Payment reports 99900 but booking expects 49900
    const body = makeEvent({
      payment: { id: "pay_x", order_id: "order_test123", amount: 99900, notes: { gymId: "gym1", serviceId: "svc1" } },
    });
    const res = makeRes();
    await razorpayWebhook(makeReq(body), res);
    expect(bookingUpdateFn).not.toHaveBeenCalled();
  });

  test("updates booking to APPROVED when amounts match", async () => {
    const bookingUpdateFn = jest.fn().mockResolvedValue(undefined);
    mockBookingDocs = [{
      id: "booking1",
      data: () => ({ amountPaise: 99900, paymentId: "order_test123" }),
      ref: { update: bookingUpdateFn },
    }];
    const body = makeEvent({
      payment: { id: "pay_match", order_id: "order_test123", amount: 99900, notes: { gymId: "gym1", serviceId: "svc1" } },
    });
    const res = makeRes();
    await razorpayWebhook(makeReq(body), res);
    expect(bookingUpdateFn).toHaveBeenCalledWith(
      expect.objectContaining({ status: "approved", razorpayPaymentId: "pay_match" })
    );
  });

  test("keeps APPROVAL bookings pending after payment capture", async () => {
    const bookingUpdateFn = jest.fn().mockResolvedValue(undefined);
    mockBookingDocs = [{
      id: "booking-approval",
      data: () => ({
        amountPaise: 99900,
        paymentId: "order_test123",
        bookingType: "APPROVAL",
      }),
      ref: { update: bookingUpdateFn },
    }];
    const body = makeEvent({
      payment: { id: "pay_approval", order_id: "order_test123", amount: 99900, notes: { gymId: "gym1", serviceId: "svc1" } },
    });
    const res = makeRes();
    await razorpayWebhook(makeReq(body), res);
    expect(bookingUpdateFn).toHaveBeenCalledWith(
      expect.objectContaining({ status: "pending", razorpayPaymentId: "pay_approval" })
    );
  });

  // ── RENEW action ──────────────────────────────────────────────────────────

  test("RENEW: updates membershipRenewedAt and clears pausedUntilMs", async () => {
    const body = makeEvent({
      payment: {
        id: "pay_renew", order_id: "order_renew", amount: 99900,
        notes: { gymId: "gym1", userId: "user1", action: "RENEW", expectedAmount: "99900" },
      },
    });
    const res = makeRes();
    await razorpayWebhook(makeReq(body), res);
    expect(mockMemberUpdate).toHaveBeenCalledWith(
      expect.objectContaining({
        membershipRenewedAt: expect.any(Number),
        pausedUntilMs: "__DELETE__",
      })
    );
  });

  // ── UPGRADE action ────────────────────────────────────────────────────────

  test("UPGRADE: updates membershipTier from payment notes", async () => {
    const body = makeEvent({
      payment: {
        id: "pay_upgrade", order_id: "order_upgrade", amount: 199900,
        notes: {
          gymId: "gym1",
          userId: "user1",
          action: "UPGRADE",
          targetTier: "elite",
          expectedAmount: "199900",
        },
      },
    });
    const res = makeRes();
    await razorpayWebhook(makeReq(body), res);
    expect(mockMemberUpdate).toHaveBeenCalledWith(
      expect.objectContaining({ membershipTier: "elite", upgradedAt: expect.any(Number) })
    );
  });

  test("RENEW: skips membership update when amount does not match current tier price", async () => {
    const body = makeEvent({
      payment: {
        id: "pay_renew_bad",
        order_id: "order_renew_bad",
        amount: 49900,
        notes: { gymId: "gym1", userId: "user1", action: "RENEW", expectedAmount: "99900" },
      },
    });
    const res = makeRes();
    await razorpayWebhook(makeReq(body), res);
    expect(mockMemberUpdate).not.toHaveBeenCalled();
    expect(res._status).toBe(200);
  });

  test("UPGRADE: skips membership update when amount does not match target tier price", async () => {
    const body = makeEvent({
      payment: {
        id: "pay_upgrade_bad",
        order_id: "order_upgrade_bad",
        amount: 99900,
        notes: {
          gymId: "gym1",
          userId: "user1",
          action: "UPGRADE",
          targetTier: "elite",
          expectedAmount: "199900",
        },
      },
    });
    const res = makeRes();
    await razorpayWebhook(makeReq(body), res);
    expect(mockMemberUpdate).not.toHaveBeenCalled();
    expect(res._status).toBe(200);
  });

  test("returns 400 for malformed but signed webhook payload", async () => {
    const body = { event: "payment.captured", payload: {} };
    const res = makeRes();
    await razorpayWebhook(makeReq(body), res);
    expect(res._status).toBe(400);
  });
});

