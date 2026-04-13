jest.mock("firebase-admin", () => ({
  apps: [],
  initializeApp: jest.fn(),
  firestore: {
    Timestamp: {
      fromMillis: (ms: number) => ({
        toMillis: () => ms,
      }),
    },
  },
}));

import { retentionDaysFor, ttlTimestampFor, ttlTimestampForUnsafe } from "../src/services/ttlPolicies";

describe("ttlPolicies", () => {
  test("returns deterministic TTL timestamp for supported collection", () => {
    const base = 1_700_000_000_000;
    const ttl = ttlTimestampFor("dsarExports", base);

    expect(ttl.toMillis()).toBe(base + (7 * 24 * 60 * 60 * 1000));
  });

  test("exposes configured retention days", () => {
    expect(retentionDaysFor("chatMessages")).toBe(90);
    expect(retentionDaysFor("consentRecords")).toBe(365 * 3);
  });

  test("rejects unsupported collection names", () => {
    expect(() => ttlTimestampForUnsafe("unknown_collection")).toThrow("Unsupported TTL collection");
  });
});
