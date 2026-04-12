const mockCreateOrder = jest.fn().mockResolvedValue({ id: "order_123" });
const mockAuditLog = jest.fn().mockResolvedValue(undefined);
const mockBookingSet = jest.fn().mockResolvedValue(undefined);
const mockUserSet = jest.fn().mockResolvedValue(undefined);
const mockLoggerInfo = jest.fn();
const mockLoggerError = jest.fn();

let mockMemberExists = true;
let mockMemberData: Record<string, unknown> = { membershipTier: "standard" };
let mockServiceExists = true;
let mockServiceData: Record<string, unknown> = {
  isActive: true,
  bookingType: "PREPAID",
  includedInTiers: ["premium"],
  payPerUsePrice: 499,
};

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
  })),
  collection: jest.fn((name: string) => {
    if (name === "users") {
      return {
        doc: jest.fn(() => ({
          set: mockUserSet,
        })),
      };
    }

    if (name === "gyms") {
      return {
        doc: jest.fn(() => ({
          collection: jest.fn((sub: string) => {
            if (sub === "members") {
              return {
                doc: jest.fn(() => ({
                  get: jest.fn().mockResolvedValue({
                    exists: mockMemberExists,
                    data: () => mockMemberData,
                  }),
                })),
              };
            }

            if (sub === "services") {
              return {
                doc: jest.fn(() => ({
                  get: jest.fn().mockResolvedValue({
                    exists: mockServiceExists,
                    data: () => mockServiceData,
                  }),
                })),
              };
            }

            if (sub === "bookings") {
              return {
                doc: jest.fn(() => ({
                  id: "booking_1",
                  set: mockBookingSet,
                })),
              };
            }

            return { doc: jest.fn() };
          }),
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

    return { doc: jest.fn() };
  }),
};

const mockFirestoreFn: any = jest.fn(() => mockDb);
mockFirestoreFn.FieldValue = {
  arrayUnion: jest.fn((...args: string[]) => args),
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
  },
  logger: { error: mockLoggerError, info: mockLoggerInfo },
}));

jest.mock("../src/services/razorpay", () => ({
  createOrder: mockCreateOrder,
}));

jest.mock("../src/services/audit", () => ({
  auditLog: mockAuditLog,
}));

function makeReq(body: Record<string, unknown>) {
  return {
    method: "POST",
    headers: {
      authorization: "Bearer valid-token",
      "x-firebase-appcheck": "valid-app-check",
    } as Record<string, string>,
    get: jest.fn().mockReturnValue(undefined),
    body,
  } as any;
}

function makeRes() {
  const res: any = { _status: 0, _body: null as unknown };
  res.status = jest.fn().mockImplementation((code: number) => {
    res._status = code;
    return res;
  });
  res.json = jest.fn().mockImplementation((body: unknown) => {
    res._body = body;
    return res;
  });
  return res;
}

describe("createBooking", () => {
  let createBooking: Function;

  beforeEach(() => {
    jest.resetModules();
    jest.clearAllMocks();
    mockLoggerInfo.mockClear();
    mockLoggerError.mockClear();
    mockMemberExists = true;
    mockMemberData = { membershipTier: "standard" };
    mockServiceExists = true;
    mockServiceData = {
      isActive: true,
      bookingType: "PREPAID",
      includedInTiers: ["premium"],
      payPerUsePrice: 499,
    };
    createBooking = require("../src/booking").createBooking;
  });

  test("rejects bookingType mismatch when client asks for INSTANT but service is PREPAID", async () => {
    const req = makeReq({
      gymId: "gym1",
      userId: "user1",
      serviceId: "svc1",
      slotTime: Date.now() + 10000,
      bookingType: "INSTANT",
    });
    const res = makeRes();

    await createBooking(req, res);

    expect(res._status).toBe(400);
    expect(mockCreateOrder).not.toHaveBeenCalled();
    expect(mockBookingSet).not.toHaveBeenCalled();
  });

  test("rejects bookingType mismatch when client asks for INSTANT but service is APPROVAL", async () => {
    mockServiceData = {
      isActive: true,
      bookingType: "APPROVAL",
      includedInTiers: ["standard"],
      payPerUsePrice: 199,
    };
    const req = makeReq({
      gymId: "gym1",
      userId: "user1",
      serviceId: "svc1",
      slotTime: Date.now() + 10000,
      bookingType: "INSTANT",
    });
    const res = makeRes();

    await createBooking(req, res);

    expect(res._status).toBe(400);
    expect(mockCreateOrder).not.toHaveBeenCalled();
    expect(mockBookingSet).not.toHaveBeenCalled();
  });

  test("writes gymIds to users profile during booking creation", async () => {
    const req = makeReq({
      gymId: "gym1",
      userId: "user1",
      serviceId: "svc1",
      slotTime: Date.now() + 10000,
      bookingType: "PREPAID",
    });
    const res = makeRes();

    await createBooking(req, res);

    expect(mockUserSet).toHaveBeenCalledWith(
      { gymId: "gym1", gymIds: ["gym1"] },
      { merge: true }
    );
  });

  test("rejects malformed payload with explicit 400 validation details", async () => {
    const req = makeReq({
      gymId: "gym1",
      userId: "user_1",
      serviceId: "svc1",
      slotTime: Date.now() + 10000,
      bookingType: "PREPAID",
    });
    const res = makeRes();

    await createBooking(req, res);

    expect(res._status).toBe(400);
    expect(res._body).toEqual(expect.objectContaining({ error: "Invalid request body" }));
    expect(res._body.details).toBeDefined();
  });

  test("returns 401 when App Check token is missing", async () => {
    const req = makeReq({
      gymId: "gym1",
      userId: "user1",
      serviceId: "svc1",
      slotTime: Date.now() + 10000,
      bookingType: "PREPAID",
    });
    req.headers = { authorization: "Bearer valid-token" };
    const res = makeRes();

    await createBooking(req, res);

    expect(res._status).toBe(401);
    expect(res._body).toEqual(expect.objectContaining({
      error: "Missing App Check token",
      code: "MISSING_APP_CHECK_TOKEN",
    }));
    expect(mockLoggerInfo).toHaveBeenCalledWith(
      "request_boundary_denied",
      expect.objectContaining({
        route: "booking.createBooking",
        code: "MISSING_APP_CHECK_TOKEN",
      })
    );
  });
});
