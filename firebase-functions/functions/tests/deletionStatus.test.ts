jest.mock("firebase-admin", () => ({
  apps: [],
  initializeApp: jest.fn(),
  firestore: {
    Timestamp: {
      fromMillis: (ms: number) => ({ toMillis: () => ms }),
    },
  },
}));

import { acknowledgeClientCleanup, markBackendCleared } from "../src/services/deletionStatus";

type Store = Map<string, Record<string, unknown>>;

function makeDb(store: Store) {
  return {
    collection: (name: string) => ({
      doc: (id: string) => {
        const path = `${name}/${id}`;
        return {
          get: async () => {
            const data = store.get(path);
            return {
              exists: data != null,
              data: () => data,
            };
          },
          set: async (value: Record<string, unknown>, options?: { merge?: boolean }) => {
            if (options?.merge) {
              store.set(path, { ...(store.get(path) ?? {}), ...value });
              return;
            }
            store.set(path, { ...value });
          },
        };
      },
    }),
  } as any;
}

describe("deletionStatus service", () => {
  test("markBackendCleared keeps pending status when cleanup is missing", async () => {
    const store: Store = new Map();
    const db = makeDb(store);

    await markBackendCleared(db, "user-1", "run-1", ["member_app"]);

    const data = store.get("deletion_status/user-1") as Record<string, unknown>;
    expect(data.status).toBe("client_cleanup_pending");
  });

  test("markBackendCleared upgrades to verified_complete when cleanup was already acknowledged", async () => {
    const store: Store = new Map();
    const db = makeDb(store);

    await acknowledgeClientCleanup(db, "user-2", "member_app", { localDataCleared: true });
    await markBackendCleared(db, "user-2", "run-2", ["member_app"]);

    const data = store.get("deletion_status/user-2") as Record<string, unknown>;
    expect(data.status).toBe("verified_complete");
  });
});
