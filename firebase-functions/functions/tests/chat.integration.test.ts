const mockBatchSet = jest.fn();
const mockBatchCommit = jest.fn().mockResolvedValue(undefined);
const mockSend = jest.fn().mockRejectedValue(new Error("fcm down"));
const activeDeletionUsers = new Set<string>();
const mockLoggerInfo = jest.fn();
const mockLoggerError = jest.fn();

function makeExistDoc(data: Record<string, unknown>) {
  return { exists: true, data: () => data };
}

const mockDb = {
  batch: jest.fn(() => ({
    set: mockBatchSet,
    commit: mockBatchCommit,
  })),
  runTransaction: jest.fn(async (updateFn: Function) => {
    await updateFn({
      get: async (docRef: { get?: () => Promise<{ exists: boolean; data: () => Record<string, unknown> }> }) => (
        typeof docRef.get === "function"
          ? docRef.get()
          : { exists: false, data: () => ({}) }
      ),
      set: (
        docRef: unknown,
        value: Record<string, unknown>,
        options?: { merge?: boolean },
      ) => {
        mockBatchSet(docRef, value, options);
      },
    });
    await mockBatchCommit();
  }),
  collection: jest.fn((name: string) => {
    if (name === "gyms") {
      return {
        doc: jest.fn((gymId: string) => ({
          collection: jest.fn((sub: string) => {
            if (sub === "members") {
              return {
                doc: jest.fn((id: string) => ({
                  get: jest.fn().mockResolvedValue(
                    id === "member1" ? makeExistDoc({ trainerId: "trainer1" }) : { exists: false, data: () => ({}) }
                  ),
                })),
              };
            }
            if (sub === "trainers") {
              return {
                doc: jest.fn((id: string) => ({
                  get: jest.fn().mockResolvedValue(
                    id === "trainer1" ? makeExistDoc({}) : { exists: false, data: () => ({}) }
                  ),
                  collection: jest.fn(() => ({ doc: jest.fn(() => ({})) })),
                })),
              };
            }
            return { doc: jest.fn() };
          }),
        })),
      };
    }

    if (name === "conversations") {
      return {
        doc: jest.fn((id: string) => ({
          id,
          collection: jest.fn(() => ({
            doc: jest.fn(() => ({ id: "msg_1" })),
          })),
        })),
      };
    }

    if (name === "users") {
      return {
        doc: jest.fn((id: string) => ({
          collection: jest.fn(() => ({
            doc: jest.fn(() => ({
              get: jest.fn().mockResolvedValue(
                id === "trainer1"
                  ? makeExistDoc({ fcmToken: "token123" })
                  : { exists: false, data: () => ({}) }
              ),
            })),
          })),
        })),
      };
    }

    if (name === "deletion_run_locks") {
      return {
        doc: jest.fn((id: string) => ({
          get: jest.fn().mockResolvedValue({
            exists: activeDeletionUsers.has(id),
            data: () => ({
              activeDeletion: activeDeletionUsers.has(id),
              updatedAt: Date.now(),
            }),
          }),
        })),
      };
    }

    return { doc: jest.fn() };
  }),
};

jest.mock("firebase-admin", () => ({
  apps: [],
  initializeApp: jest.fn(),
  auth: jest.fn(() => ({
    verifyIdToken: jest.fn().mockResolvedValue({ uid: "member1" }),
  })),
  appCheck: jest.fn(() => ({
    verifyToken: jest.fn().mockResolvedValue({ appId: "test-app" }),
  })),
  firestore: jest.fn(() => mockDb),
  messaging: jest.fn(() => ({
    send: mockSend,
  })),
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

function makeReq(body: Record<string, unknown>) {
  const req: any = {
    method: "POST",
    headers: {
      authorization: "Bearer valid-token",
      "x-firebase-appcheck": "valid-app-check",
    } as Record<string, string>,
    get: jest.fn((name: string) => {
      if (name.toLowerCase() === "x-firebase-appcheck") {
        return req.headers["x-firebase-appcheck"];
      }
      return undefined;
    }),
    body,
  };
  return req;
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

describe("storeChatMessage", () => {
  let storeChatMessage: Function;

  beforeEach(() => {
    jest.resetModules();
    jest.clearAllMocks();
    mockLoggerInfo.mockClear();
    mockLoggerError.mockClear();
    activeDeletionUsers.clear();
    storeChatMessage = require("../src/chat").storeChatMessage;
  });

  test("returns standardized boundary error when App Check token is missing", async () => {
    const req = makeReq({
      fromUserId: "member1",
      toUserId: "trainer1",
      gymId: "gym-west",
      ciphertextBase64: "Y2lwaGVy",
      timestamp: Date.now(),
    });
    req.get = jest.fn((name: string) => {
      if (name.toLowerCase() === "x-request-id") {
        return "chat-req-1";
      }
      return undefined;
    });
    delete req.headers["x-firebase-appcheck"];
    const res = makeRes();

    await storeChatMessage(req, res);

    expect(res._status).toBe(401);
    expect(res._body).toEqual(expect.objectContaining({
      error: "Missing App Check token",
      code: "MISSING_APP_CHECK_TOKEN",
    }));
    expect(mockLoggerInfo).toHaveBeenCalledWith(
      "request_boundary_denied",
      expect.objectContaining({
        route: "chat.storeChatMessage",
        code: "MISSING_APP_CHECK_TOKEN",
      })
    );
  });

  test("scopes conversationId by gymId so same users in different gyms do not collide", async () => {
    const { buildConversationId } = require("../src/contracts/boundary");
    const req = makeReq({
      fromUserId: "member1",
      toUserId: "trainer1",
      gymId: "gym-west",
      ciphertextBase64: "Y2lwaGVy",
      timestamp: Date.now(),
    });
    const res = makeRes();

    await storeChatMessage(req, res);

    expect(res._body).toEqual(
      expect.objectContaining({
        conversationId: buildConversationId("gym-west", "member1", "trainer1"),
      })
    );
  });

  test("does not fail the request when FCM send fails after message commit", async () => {
    const req = makeReq({
      fromUserId: "member1",
      toUserId: "trainer1",
      gymId: "gym-west",
      ciphertextBase64: "Y2lwaGVy",
      timestamp: Date.now(),
    });
    const res = makeRes();

    await storeChatMessage(req, res);

    expect(mockBatchCommit).toHaveBeenCalled();
    expect(res._status).toBe(201);
  });

  test("rejects malformed payload with explicit 400 validation details", async () => {
    const req = makeReq({
      fromUserId: "member_1",
      toUserId: "trainer1",
      gymId: "gym-west",
      ciphertextBase64: "Y2lwaGVy",
      timestamp: Date.now(),
    });
    const res = makeRes();

    await storeChatMessage(req, res);

    expect(res._status).toBe(400);
    expect(res._body).toEqual(expect.objectContaining({ error: "Invalid request" }));
    expect(res._body.details).toBeDefined();
  });

  test("rejects writes while deletion is active for either participant", async () => {
    activeDeletionUsers.add("member1");
    const req = makeReq({
      fromUserId: "member1",
      toUserId: "trainer1",
      gymId: "gym-west",
      ciphertextBase64: "Y2lwaGVy",
      timestamp: Date.now(),
    });
    const res = makeRes();

    await storeChatMessage(req, res);

    expect(res._status).toBe(409);
    expect(mockBatchCommit).not.toHaveBeenCalled();
  });
});
