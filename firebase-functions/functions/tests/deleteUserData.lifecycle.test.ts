import { DeletionPlan, executeDeletionChunk } from "../src/services/deletionLifecycle";

jest.mock("firebase-admin", () => ({
  apps: [],
  initializeApp: jest.fn(),
  firestore: jest.fn(() => ({})),
}));

jest.mock("firebase-functions", () => ({
  runWith: () => ({
    https: {
      onRequest: (fn: Function) => fn,
      onCall: (fn: Function) => fn,
    },
  }),
  https: {
    onCall: (fn: Function) => fn,
    HttpsError: class HttpsError extends Error {
      constructor(public code: string, message: string) {
        super(message);
      }
    },
  },
  logger: { error: jest.fn(), info: jest.fn() },
}));

describe("deletionLifecycle chunk execution", () => {
  test("processes at most maxOperationsPerRun and returns next cursor", async () => {
    const op1 = jest.fn().mockResolvedValue(undefined);
    const op2 = jest.fn().mockResolvedValue(undefined);
    const op3 = jest.fn().mockResolvedValue(undefined);
    const plan: DeletionPlan = {
      uid: "user1",
      gymIds: ["gym1"],
      operations: [
        { id: "op-1", execute: op1 },
        { id: "op-2", execute: op2 },
        { id: "op-3", execute: op3 },
      ],
    };

    const first = await executeDeletionChunk(plan, "run-1", 0, 1);

    expect(op1).toHaveBeenCalledTimes(1);
    expect(op2).not.toHaveBeenCalled();
    expect(first.status).toBe("in_progress");
    expect(first.nextCursor).toBe("1");
    expect(first.remainingOps).toBe(2);
  });

  test("resumes from checkpoint cursor without replaying prior operations", async () => {
    const op1 = jest.fn().mockResolvedValue(undefined);
    const op2 = jest.fn().mockResolvedValue(undefined);
    const op3 = jest.fn().mockResolvedValue(undefined);
    const plan: DeletionPlan = {
      uid: "user1",
      gymIds: ["gym1"],
      operations: [
        { id: "op-1", execute: op1 },
        { id: "op-2", execute: op2 },
        { id: "op-3", execute: op3 },
      ],
    };

    await executeDeletionChunk(plan, "run-1", 0, 1);
    const resumed = await executeDeletionChunk(plan, "run-1", 1, 2);

    expect(op1).toHaveBeenCalledTimes(1);
    expect(op2).toHaveBeenCalledTimes(1);
    expect(op3).toHaveBeenCalledTimes(1);
    expect(resumed.status).toBe("completed");
    expect(resumed.nextCursor).toBeNull();
    expect(resumed.remainingOps).toBe(0);
  });

  test("marks chunk as partial_failure when an operation fails", async () => {
    const plan: DeletionPlan = {
      uid: "user1",
      gymIds: ["gym1"],
      operations: [
        { id: "op-ok", execute: jest.fn().mockResolvedValue(undefined) },
        { id: "op-fail", execute: jest.fn().mockRejectedValue(new Error("delete failed")) },
      ],
    };

    const result = await executeDeletionChunk(plan, "run-1", 0, 2);

    expect(result.status).toBe("partial_failure");
    expect(result.completedOps).toBe(1);
    expect(result.nextCursor).toBe("1");
    expect(result.failures).toEqual([
      expect.objectContaining({ operationId: "op-fail", message: "delete failed" }),
    ]);
  });

  test("keeps cursor pinned on the failing operation for safe retries", async () => {
    const plan: DeletionPlan = {
      uid: "user1",
      gymIds: ["gym1"],
      operations: [
        { id: "op-fail-first", execute: jest.fn().mockRejectedValue(new Error("budget exceeded")) },
        { id: "op-next", execute: jest.fn().mockResolvedValue(undefined) },
      ],
    };

    const result = await executeDeletionChunk(plan, "run-1", 0, 1);

    expect(result.status).toBe("partial_failure");
    expect(result.completedOps).toBe(0);
    expect(result.nextCursor).toBe("0");
    expect(result.remainingOps).toBe(2);
    expect(result.failures).toEqual([
      expect.objectContaining({ operationId: "op-fail-first", message: "budget exceeded" }),
    ]);
  });
});

describe("deleteUserData resume safety", () => {
  test("rejects checkpoint reuse across different users", async () => {
    const deleteUserData = require("../src/deleteUserData").deleteUserData;
    await expect(
      deleteUserData(
        { checkpoint: { runId: "run-1", uid: "another-user", nextCursor: "1" } },
        { auth: { uid: "user1" }, app: { appId: "test-app" } },
      ),
    ).rejects.toThrow();
  });
});
