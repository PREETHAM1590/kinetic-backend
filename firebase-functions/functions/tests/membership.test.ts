/**
 * Unit tests for manageMembership HTTP function.
 * Schema validation, auth guard, and all 4 actions tested.
 */

// ────────────────────────────────────────────────────────────────────────────
// Mock setup
// ────────────────────────────────────────────────────────────────────────────

const mockAuditLog = jest.fn().mockResolvedValue(undefined);
const mockCreateOrder = jest.fn().mockResolvedValue({ id: "order_abc123" });
const mockMemberUpdate = jest.fn().mockResolvedValue(undefined);
const mockUserSet = jest.fn().mockResolvedValue(undefined);
const mockLoggerInfo = jest.fn();
const mockLoggerError = jest.fn();

// Member doc — configurable per test
let mockMemberExists = true;
let mockMemberData: Record<string, unknown> = { membershipTier: "STANDARD" };

const mockDb = {
  runTransaction: jest.fn(async (updateFn: Function) => updateFn({
    get: async (docRef: { get?: () => Promise<{ exists: boolean; data: () => Record<string, unknown> }> }) => (
      typeof docRef.get === "function"
        ? docRef.get()
        : { exists: false, data: () => ({}) }
    ),
    set: (
      docRef: { set: (value: Record<string, unknown>, options?: { merge?: boolean }) => Promise<void> },
      value: Record<string, unknown>,
      options?: { merge?: boolean },
    ) => docRef.set(value, options),
    update: (
      docRef: { update: (value: Record<string, unknown>) => Promise<void> },
      value: Record<string, unknown>,
    ) => docRef.update(value),
  })),
  collection: jest.fn((name: string) => {
    if (name === "users") {
      return {
        doc: jest.fn(() => ({
          set: mockUserSet,
        })),
      };
    }
    if (name === "deletion_run_locks") {
      return {
        doc: jest.fn(() => ({
          get: jest.fn().mockResolvedValue({ exists: false, data: () => ({}) }),
        })),
      };
    }
    return {
      doc: jest.fn(() => ({
        collection: jest.fn(() => ({
          doc: jest.fn(() => ({
            get: jest.fn().mockImplementation(() =>
              Promise.resolve({
                exists: mockMemberExists,
                data: () => mockMemberData,
              })
            ),
            update: mockMemberUpdate,
          })),
        })),
      })),
    };
  }),
};

// admin.firestore must be a callable fn with FieldValue as a property
const mockFirestoreFn: any = jest.fn(() => mockDb);
mockFirestoreFn.FieldValue = {
  delete: jest.fn(() => "__DELETE__"),
  arrayUnion: jest.fn((...args: any[]) => args),
};

jest.mock("firebase-admin", () => ({
  apps: [],
  initializeApp: jest.fn(),
  auth: jest.fn(() => ({
    verifyIdToken: jest.fn().mockResolvedValue({ uid: "user1" }),
  })),
  appCheck: jest.fn(() => ({
    verifyToken: jest.fn().mockResolvedValue({}),
  })),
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
    HttpsError: class HttpsError extends Error {
      constructor(public code: string, message: string) {
        super(message);
      }
    },
  },
  logger: { error: mockLoggerError, info: mockLoggerInfo },
}));

jest.mock("../src/services/razorpay", () => ({
  createOrder: mockCreateOrder,
}));

jest.mock("../src/services/audit", () => ({
  auditLog: mockAuditLog,
}));

// ────────────────────────────────────────────────────────────────────────────
// Helpers to build req/res mocks
// ────────────────────────────────────────────────────────────────────────────

function makeReq(overrides: Partial<{
  method: string;
  headers: Record<string, string>;
  body: Record<string, unknown>;
}> = {}) {
  const req: any = {
    method: "POST",
    headers: {
      authorization: "Bearer valid-token",
      "x-firebase-appcheck": "valid-app-check",
    },
    body: {
      gymId: "gym1",
      userId: "user1",
      action: "PAUSE",
      pauseUntilMs: Date.now() + 86400000,
    },
    get: jest.fn((name: string) => {
      if (name.toLowerCase() === "x-firebase-appcheck") {
        return req.headers["x-firebase-appcheck"];
      }
      return undefined;
    }),
    ...overrides,
  };
  return req;
}

function makeRes() {
  const res: any = {
    status: jest.fn().mockReturnThis(),
    json: jest.fn().mockReturnThis(),
    _status: 0,
    _body: null as unknown,
  };
  res.status.mockImplementation((code: number) => {
    res._status = code;
    return res;
  });
  res.json.mockImplementation((body: unknown) => {
    res._body = body;
    return res;
  });
  return res;
}

// ────────────────────────────────────────────────────────────────────────────
// Schema tests (pure, no Firestore needed)
// ────────────────────────────────────────────────────────────────────────────

const { MembershipSchema } = require("../src/membership");

describe("MembershipSchema validation", () => {
  test("rejects missing gymId", () => {
    const result = MembershipSchema.safeParse({ userId: "u1", action: "PAUSE" });
    expect(result.success).toBe(false);
  });

  test("rejects invalid action", () => {
    const result = MembershipSchema.safeParse({ gymId: "g1", userId: "u1", action: "CANCEL" });
    expect(result.success).toBe(false);
  });

  test("rejects PAUSE without pauseUntilMs", () => {
    const result = MembershipSchema.safeParse({
      gymId: "g1", userId: "u1", action: "PAUSE",
    });
    expect(result.success).toBe(false);
  });

  test("accepts PAUSE with pauseUntilMs", () => {
    const result = MembershipSchema.safeParse({
      gymId: "g1", userId: "u1", action: "PAUSE", pauseUntilMs: Date.now() + 1000,
    });
    expect(result.success).toBe(true);
  });

  test("accepts RESUME", () => {
    const result = MembershipSchema.safeParse({ gymId: "g1", userId: "u1", action: "RESUME" });
    expect(result.success).toBe(true);
  });

  test("accepts RENEW", () => {
    const result = MembershipSchema.safeParse({ gymId: "g1", userId: "u1", action: "RENEW" });
    expect(result.success).toBe(true);
  });

  test("rejects UPGRADE without targetTier", () => {
    const result = MembershipSchema.safeParse({
      gymId: "g1", userId: "u1", action: "UPGRADE",
    });
    expect(result.success).toBe(false);
  });

  test("accepts UPGRADE with targetTier", () => {
    const result = MembershipSchema.safeParse({
      gymId: "g1", userId: "u1", action: "UPGRADE", targetTier: "ELITE",
    });
    expect(result.success).toBe(true);
  });
});

// ────────────────────────────────────────────────────────────────────────────
// HTTP function integration tests
// ────────────────────────────────────────────────────────────────────────────

describe("manageMembership HTTP function", () => {
  let manageMembership: Function;

  beforeEach(() => {
    jest.resetModules();
    jest.clearAllMocks();
    mockLoggerInfo.mockClear();
    mockLoggerError.mockClear();
    mockMemberExists = true;
    mockMemberData = { membershipTier: "STANDARD" };
    manageMembership = require("../src/membership").manageMembership;
  });

  test("returns 405 for non-POST methods", async () => {
    const req = makeReq({ method: "GET" });
    const res = makeRes();
    await manageMembership(req, res);
    expect(res._status).toBe(405);
  });

  test("returns 401 when Authorization header is missing", async () => {
    const req = makeReq({ headers: {} });
    const res = makeRes();
    await manageMembership(req, res);
    expect(res._status).toBe(401);
  });

  test("returns 401 when App Check token is missing", async () => {
    const req = makeReq({
      headers: { authorization: "Bearer valid-token" },
    });
    const res = makeRes();
    await manageMembership(req, res);
    expect(res._status).toBe(401);
    expect(res._body).toEqual(expect.objectContaining({
      error: "Missing App Check token",
      code: "MISSING_APP_CHECK_TOKEN",
    }));
    expect(mockLoggerInfo).toHaveBeenCalledWith(
      "request_boundary_denied",
      expect.objectContaining({
        route: "membership.manageMembership",
        code: "MISSING_APP_CHECK_TOKEN",
      })
    );
  });

  test("returns 400 for invalid request body", async () => {
    const req = makeReq({ body: { gymId: "g1" } }); // missing userId + action
    const res = makeRes();
    await manageMembership(req, res);
    expect(res._status).toBe(400);
  });

  test("returns 404 when member does not exist", async () => {
    mockMemberExists = false;
    const req = makeReq();
    const res = makeRes();
    await manageMembership(req, res);
    expect(res._status).toBe(404);
  });

  test("PAUSE: returns 400 when pauseUntilMs is missing", async () => {
    const req = makeReq({
      body: { gymId: "gym1", userId: "user1", action: "PAUSE" }, // no pauseUntilMs
    });
    const res = makeRes();
    await manageMembership(req, res);
    expect(res._status).toBe(400);
  });

  test("PAUSE: updates pausedUntilMs and returns PAUSED", async () => {
    const pauseUntilMs = Date.now() + 86400000;
    const req = makeReq({
      body: { gymId: "gym1", userId: "user1", action: "PAUSE", pauseUntilMs },
    });
    const res = makeRes();
    await manageMembership(req, res);
    expect(res._status).toBe(200);
    expect(res._body).toMatchObject({ status: "PAUSED", pausedUntilMs: pauseUntilMs });
    expect(mockMemberUpdate).toHaveBeenCalledWith({ pausedUntilMs: pauseUntilMs });
  });

  test("PAUSE: writes audit log", async () => {
    const req = makeReq({
      body: { gymId: "gym1", userId: "user1", action: "PAUSE", pauseUntilMs: Date.now() + 1000 },
    });
    const res = makeRes();
    await manageMembership(req, res);
    expect(mockAuditLog).toHaveBeenCalledWith(
      expect.objectContaining({ action: "membership_changed", uid: "user1", gymId: "gym1" })
    );
  });

  test("writes gymIds to user profile so erasure can find memberships even without bookings", async () => {
    const req = makeReq({
      body: { gymId: "gym1", userId: "user1", action: "PAUSE", pauseUntilMs: Date.now() + 1000 },
    });
    const res = makeRes();
    await manageMembership(req, res);
    expect(mockUserSet).toHaveBeenCalledWith(
      { gymId: "gym1", gymIds: ["gym1"] },
      { merge: true }
    );
  });

  test("RESUME: clears pausedUntilMs and returns ACTIVE", async () => {
    const req = makeReq({
      body: { gymId: "gym1", userId: "user1", action: "RESUME" },
    });
    const res = makeRes();
    await manageMembership(req, res);
    expect(res._status).toBe(200);
    expect(res._body).toMatchObject({ status: "ACTIVE" });
    // Verify update was called (FieldValue.delete() sentinel used for pausedUntilMs removal)
    expect(mockMemberUpdate).toHaveBeenCalledWith(
      expect.objectContaining({ pausedUntilMs: "__DELETE__" })
    );
  });

  test("RENEW: returns PAYMENT_REQUIRED with razorpayOrderId", async () => {
    const req = makeReq({
      body: { gymId: "gym1", userId: "user1", action: "RENEW" },
    });
    const res = makeRes();
    await manageMembership(req, res);
    expect(res._status).toBe(200);
    expect(res._body).toMatchObject({
      status: "PAYMENT_REQUIRED",
      razorpayOrderId: "order_abc123",
    });
    expect(mockCreateOrder).toHaveBeenCalledWith(
      99900,
      expect.any(String),
      expect.objectContaining({
        gymId: "gym1",
        userId: "user1",
        action: "RENEW",
        tier: "standard",
        expectedAmount: "99900",
      })
    );
  });

  test("UPGRADE: returns 400 when targetTier is invalid", async () => {
    const req = makeReq({
      body: { gymId: "gym1", userId: "user1", action: "UPGRADE", targetTier: "DIAMOND" },
    });
    const res = makeRes();
    await manageMembership(req, res);
    expect(res._status).toBe(400);
  });

  test("UPGRADE: rejects same-tier upgrade", async () => {
    mockMemberData = { membershipTier: "elite" };
    const req = makeReq({
      body: { gymId: "gym1", userId: "user1", action: "UPGRADE", targetTier: "ELITE" },
    });
    const res = makeRes();
    await manageMembership(req, res);
    expect(res._status).toBe(400);
    expect(mockCreateOrder).not.toHaveBeenCalled();
  });

  test("UPGRADE: rejects downgrade request", async () => {
    mockMemberData = { membershipTier: "premium" };
    const req = makeReq({
      body: { gymId: "gym1", userId: "user1", action: "UPGRADE", targetTier: "STANDARD" },
    });
    const res = makeRes();
    await manageMembership(req, res);
    expect(res._status).toBe(400);
    expect(mockCreateOrder).not.toHaveBeenCalled();
  });

  test("UPGRADE: creates order for valid tier and returns PAYMENT_REQUIRED", async () => {
    const req = makeReq({
      body: { gymId: "gym1", userId: "user1", action: "UPGRADE", targetTier: "ELITE" },
    });
    const res = makeRes();
    await manageMembership(req, res);
    expect(res._status).toBe(200);
    expect(res._body).toMatchObject({
      status: "PAYMENT_REQUIRED",
      razorpayOrderId: "order_abc123",
    });
    // ELITE = 199900 paise
    expect(mockCreateOrder).toHaveBeenCalledWith(
      199900,
      expect.any(String),
      expect.objectContaining({
        gymId: "gym1",
        userId: "user1",
        action: "UPGRADE",
        targetTier: "elite",
        expectedAmount: "199900",
      })
    );
  });
});
