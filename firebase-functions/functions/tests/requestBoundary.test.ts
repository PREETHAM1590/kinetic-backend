import { z } from "zod";

jest.mock("firebase-admin", () => {
  const verifyIdToken = jest.fn().mockResolvedValue({ uid: "user-1" });
  const verifyToken = jest.fn().mockResolvedValue({ appId: "app-1" });

  return {
    apps: [],
    initializeApp: jest.fn(),
    auth: jest.fn(() => ({ verifyIdToken })),
    appCheck: jest.fn(() => ({ verifyToken })),
    firestore: jest.fn(() => ({
      collection: jest.fn(() => ({
        doc: jest.fn(() => ({
          get: jest.fn().mockResolvedValue({ exists: false, data: () => ({}) }),
        })),
      })),
    })),
    __mock: {
      verifyIdToken,
      verifyToken,
    },
  };
});

jest.mock("firebase-functions", () => ({
  logger: { info: jest.fn(), error: jest.fn() },
  runWith: () => ({
    https: {
      onRequest: (fn: Function) => fn,
      onCall: (fn: Function) => fn,
    },
  }),
  https: {
    onRequest: (fn: Function) => fn,
  },
}));

jest.mock("../src/services/deletionGuard", () => {
  const isDeletionActive = jest.fn().mockResolvedValue(false);
  return {
    isDeletionActive,
    __mock: { isDeletionActive },
  };
});

const { withRequestBoundary } = require("../src/middleware/requestBoundary");
const deletionGuardMock = require("../src/services/deletionGuard").__mock;

function makeReq(overrides: Partial<Record<string, unknown>> = {}) {
  const req: any = {
    method: "POST",
    headers: {
      authorization: "Bearer token-1",
      "x-firebase-appcheck": "app-check-1",
    } as Record<string, string>,
    body: {
      gymId: "gym-1",
      userId: "user-1",
    },
    query: {},
    get: jest.fn((name: string) => {
      const normalized = name.toLowerCase();
      if (normalized === "x-request-id") {
        return "req-1";
      }
      if (normalized === "x-firebase-appcheck") {
        return req.headers["x-firebase-appcheck"];
      }
      return undefined;
    }),
  };
  return { ...req, ...overrides };
}

function makeRes() {
  const res: any = {
    _status: 0,
    _body: null as unknown,
  };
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

describe("withRequestBoundary", () => {
  const schema = z.object({
    gymId: z.string().min(1),
    userId: z.string().min(1),
  });

  beforeEach(() => {
    jest.clearAllMocks();
    deletionGuardMock.isDeletionActive.mockResolvedValue(false);
  });

  test("rejects request without auth header", async () => {
    const req = makeReq({ headers: { "x-firebase-appcheck": "app-check-1" } });
    const res = makeRes();

    const result = await withRequestBoundary(req, res, {
      route: "test.route",
      schema,
      resolveActorUid: (payload: { userId: string }) => payload.userId,
      resolveDeletionUids: (payload: { userId: string }) => [payload.userId],
      buildTelemetry: (payload: { gymId: string }) => ({ gymId: payload.gymId }),
    });

    expect(result).toBeNull();
    expect(res._status).toBe(401);
    expect(res._body).toEqual(expect.objectContaining({
      error: "Missing authorization token",
      code: "MISSING_AUTH_TOKEN",
    }));
  });

  test("rejects request without App Check token", async () => {
    const req = makeReq({ headers: { authorization: "Bearer token-1" } });
    req.get = jest.fn((name: string) => {
      if (name.toLowerCase() === "x-request-id") {
        return "req-2";
      }
      return undefined;
    });
    const res = makeRes();

    const result = await withRequestBoundary(req, res, {
      route: "test.route",
      schema,
      resolveActorUid: (payload: { userId: string }) => payload.userId,
      resolveDeletionUids: (payload: { userId: string }) => [payload.userId],
      buildTelemetry: (payload: { gymId: string }) => ({ gymId: payload.gymId }),
    });

    expect(result).toBeNull();
    expect(res._status).toBe(401);
    expect(res._body).toEqual(expect.objectContaining({
      error: "Missing App Check token",
      code: "MISSING_APP_CHECK_TOKEN",
    }));
  });

  test("rejects when deletion lock is active", async () => {
    deletionGuardMock.isDeletionActive.mockResolvedValue(true);
    const req = makeReq();
    const res = makeRes();

    const result = await withRequestBoundary(req, res, {
      route: "test.route",
      schema,
      resolveActorUid: (payload: { userId: string }) => payload.userId,
      resolveDeletionUids: (payload: { userId: string }) => [payload.userId],
      buildTelemetry: (payload: { gymId: string }) => ({ gymId: payload.gymId }),
    });

    expect(result).toBeNull();
    expect(res._status).toBe(409);
    expect(res._body).toEqual(expect.objectContaining({
      error: "Account deletion is in progress",
      code: "DELETION_IN_PROGRESS",
    }));
  });

  test("returns typed context and telemetry when boundary checks pass", async () => {
    const req = makeReq();
    const res = makeRes();

    const result = await withRequestBoundary(req, res, {
      route: "test.route",
      schema,
      resolveActorUid: (payload: { userId: string }) => payload.userId,
      resolveDeletionUids: (payload: { userId: string }) => [payload.userId],
      buildTelemetry: (payload: { gymId: string }) => ({ gymId: payload.gymId }),
    });

    expect(result).not.toBeNull();
    expect(result?.payload).toEqual({ gymId: "gym-1", userId: "user-1" });
    expect(result?.authUid).toBe("user-1");
    expect(result?.requestId).toBe("req-1");
    expect(result?.telemetry).toEqual({
      route: "test.route",
      requestId: "req-1",
      uid: "user-1",
      gymId: "gym-1",
      conversationId: null,
    });
  });
});
