import {
  ChatKeyBootstrapError,
  bootstrapConversationKeyForParticipants,
} from "../src/services/chatKeyBootstrap";
import { buildConversationId } from "../src/contracts/boundary";

type DocData = Record<string, unknown>;

function createSnapshot(path: string, data: DocData | null) {
  return {
    exists: data !== null,
    data: () => (data ?? {}),
    get: (field: string) => (data ?? {})[field],
    getString: (field: string) => {
      const value = (data ?? {})[field];
      return typeof value === "string" ? value : undefined;
    },
    ref: { path },
  };
}

function createFirestoreMock(seed: Record<string, DocData>) {
  const docs = new Map<string, DocData>();
  Object.entries(seed).forEach(([path, value]) => docs.set(path, { ...value }));

  const buildCollection = (basePath: string): any => ({
    doc: (id: string) => {
      const path = `${basePath}/${id}`;
      return {
        path,
        get: jest.fn(async () => createSnapshot(path, docs.has(path) ? docs.get(path)! : null)),
        set: jest.fn(async (value: DocData) => {
          docs.set(path, { ...(docs.get(path) ?? {}), ...value });
        }),
        collection: (name: string) => buildCollection(`${path}/${name}`),
      };
    },
  });

  return {
    docs,
    db: {
      collection: (name: string) => buildCollection(name),
    },
  };
}

describe("bootstrapConversationKeyForParticipants", () => {
  test("bootstraps counterpart key for valid trainer-member relationship", async () => {
    const conversationId = buildConversationId("gym1", "trainer1", "member1");
    const createdAt = Date.now();
    const keyBase64 = "U29tZUJhc2U2NEtleQ==";
    const { db, docs } = createFirestoreMock({
      "gyms/gym1/trainers/trainer1": { name: "Trainer" },
      "gyms/gym1/members/member1": { trainerId: "trainer1" },
      [`user_keys/trainer1/conversation_keys/${conversationId}`]: {
        keyBase64,
        createdAt,
      },
    });

    const result = await bootstrapConversationKeyForParticipants(
      db as any,
      "trainer1",
      {
        gymId: "gym1",
        toUserId: "member1",
        conversationId,
        keyBase64,
        createdAt,
      },
    );

    expect(result).toEqual({
      conversationId,
      status: "BOOTSTRAPPED",
    });

    expect(docs.get(`user_keys/member1/conversation_keys/${conversationId}`)).toEqual(
      expect.objectContaining({
        keyBase64,
        createdAt,
        bootstrappedBy: "trainer1",
      }),
    );
  });

  test("rejects tampered key parity metadata", async () => {
    const conversationId = buildConversationId("gym1", "trainer1", "member1");
    const { db } = createFirestoreMock({
      "gyms/gym1/trainers/trainer1": { name: "Trainer" },
      "gyms/gym1/members/member1": { trainerId: "trainer1" },
      [`user_keys/trainer1/conversation_keys/${conversationId}`]: {
        keyBase64: "U29tZUJhc2U2NEtleQ==",
        createdAt: 111,
      },
    });

    await expect(
      bootstrapConversationKeyForParticipants(db as any, "trainer1", {
        gymId: "gym1",
        toUserId: "member1",
        conversationId,
        keyBase64: "VGFtcGVyZWRLZXk=",
        createdAt: 111,
      }),
    ).rejects.toEqual(expect.objectContaining({
      code: "permission-denied",
      message: "Requester key metadata parity check failed",
    }));
  });

  test("rejects bootstrap when trainer-member relationship is missing", async () => {
    const conversationId = buildConversationId("gym1", "trainer1", "member1");
    const { db } = createFirestoreMock({
      "gyms/gym1/trainers/trainer1": { name: "Trainer" },
      "gyms/gym1/members/member1": { trainerId: "another-trainer" },
      [`user_keys/trainer1/conversation_keys/${conversationId}`]: {
        keyBase64: "U29tZUJhc2U2NEtleQ==",
        createdAt: 111,
      },
    });

    await expect(
      bootstrapConversationKeyForParticipants(db as any, "trainer1", {
        gymId: "gym1",
        toUserId: "member1",
        conversationId,
        keyBase64: "U29tZUJhc2U2NEtleQ==",
        createdAt: 111,
      }),
    ).rejects.toBeInstanceOf(ChatKeyBootstrapError);

    await expect(
      bootstrapConversationKeyForParticipants(db as any, "trainer1", {
        gymId: "gym1",
        toUserId: "member1",
        conversationId,
        keyBase64: "U29tZUJhc2U2NEtleQ==",
        createdAt: 111,
      }),
    ).rejects.toEqual(expect.objectContaining({
      code: "permission-denied",
      message: "No trainer relationship between users",
    }));
  });
});
