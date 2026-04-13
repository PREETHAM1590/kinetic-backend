const mockAuditLog = jest.fn().mockResolvedValue(undefined);
const mockRegisterFcmToken = jest.fn().mockResolvedValue(undefined);
const mockUnregisterFcmToken = jest.fn().mockResolvedValue(1);
const mockAcknowledgeClientCleanup = jest.fn().mockResolvedValue({
  status: "verified_complete",
  completed: true,
});

const docStore = new Map<string, Record<string, unknown>>();
let autoIdCounter = 0;

function makeTimestamp(ms: number) {
  return {
    toMillis: () => ms,
    _seconds: Math.floor(ms / 1000),
  };
}

function makeDocRef(path: string) {
  return {
    id: path.split("/").slice(-1)[0],
    path,
    get: async () => {
      const data = docStore.get(path);
      return {
        exists: data != null,
        data: () => data,
      };
    },
    set: async (value: Record<string, unknown>, options?: { merge?: boolean }) => {
      if (options?.merge) {
        docStore.set(path, { ...(docStore.get(path) ?? {}), ...value });
        return;
      }
      docStore.set(path, { ...value });
    },
    collection: (name: string) => makeCollectionRef(`${path}/${name}`),
  };
}

function makeCollectionRef(path: string) {
  return {
    path,
    doc: (id?: string) => makeDocRef(`${path}/${id ?? `auto_${++autoIdCounter}`}`),
    add: async (value: Record<string, unknown>) => {
      const ref = makeDocRef(`${path}/auto_${++autoIdCounter}`);
      await ref.set(value);
      return ref;
    },
    where: () => ({
      where: () => ({ limit: async () => ({ docs: [] }) }),
      limit: () => ({ get: async () => ({ docs: [] }) }),
      get: async () => ({ docs: [] }),
    }),
    orderBy: () => ({
      limit: () => ({ get: async () => ({ docs: [] }) }),
    }),
    limit: () => ({ get: async () => ({ docs: [] }) }),
    get: async () => ({ docs: [] }),
  };
}

const mockDb = {
  collection: (name: string) => makeCollectionRef(name),
  collectionGroup: (_name: string) => ({
    where: () => ({
      where: () => ({ limit: () => ({ get: async () => ({ docs: [] }) }) }),
      limit: () => ({ get: async () => ({ docs: [] }) }),
      get: async () => ({ docs: [] }),
    }),
    limit: () => ({ get: async () => ({ docs: [] }) }),
    get: async () => ({ docs: [] }),
  }),
};

const mockFirestoreFn: any = jest.fn(() => mockDb);
mockFirestoreFn.Timestamp = {
  fromMillis: (ms: number) => makeTimestamp(ms),
};
mockFirestoreFn.FieldPath = {
  documentId: () => "__name__",
};
mockFirestoreFn.FieldValue = {
  delete: jest.fn(() => "__delete__"),
};

jest.mock("../src/services/audit", () => ({
  auditLog: mockAuditLog,
}));

jest.mock("../src/services/fcmTokenLifecycle", () => ({
  registerFcmToken: mockRegisterFcmToken,
  unregisterFcmToken: mockUnregisterFcmToken,
}));

jest.mock("../src/services/deletionStatus", () => ({
  acknowledgeClientCleanup: mockAcknowledgeClientCleanup,
}));

jest.mock("firebase-admin", () => ({
  apps: [],
  initializeApp: jest.fn(),
  firestore: mockFirestoreFn,
}));

jest.mock("firebase-functions", () => ({
  https: {
    onCall: (fn: Function) => fn,
    HttpsError: class HttpsError extends Error {
      constructor(public code: string, message: string, public details?: unknown) {
        super(message);
      }
    },
  },
}));

describe("privacy callables", () => {
  let api: any;

  beforeEach(() => {
    jest.resetModules();
    jest.clearAllMocks();
    docStore.clear();
    autoIdCounter = 0;
    api = require("../src/privacy");
  });

  const authContext = { auth: { uid: "user-1" }, app: { appId: "test-app" } };

  test("updateUserConsent persists and audits consent changes", async () => {
    const result = await api.updateUserConsent(
      { analyticsEnabled: true, marketingEnabled: false, source: "settings_change", version: 2 },
      authContext,
    );

    expect(result.success).toBe(true);
    expect(result.consent.analyticsEnabled).toBe(true);
    expect(result.consent.version).toBe(2);
    expect(mockAuditLog).toHaveBeenCalledWith(
      expect.objectContaining({ action: "consent_updated", uid: "user-1" }),
    );

    const consentPath = "users/user-1/privacy/consent";
    expect(docStore.get(consentPath)?.analyticsEnabled).toBe(true);
  });

  test("generateDataExport and getDataExportStatus work for owner", async () => {
    const exportResult = await api.generateDataExport({ format: "json" }, authContext);

    expect(exportResult.success).toBe(true);
    expect(typeof exportResult.exportId).toBe("string");

    const statusResult = await api.getDataExportStatus({ exportId: exportResult.exportId }, authContext);
    expect(statusResult.success).toBe(true);
    expect(statusResult.export.status).toBe("completed");
    expect(statusResult.export.format).toBe("json");
  });

  test("getDataExportStatus rejects access from another user", async () => {
    const exportResult = await api.generateDataExport({ format: "csv" }, authContext);

    await expect(
      api.getDataExportStatus(
        { exportId: exportResult.exportId },
        { auth: { uid: "user-2" }, app: { appId: "test-app" } },
      ),
    ).rejects.toThrow("Export does not belong to authenticated user");
  });

  test("register and unregister FCM token call lifecycle service", async () => {
    const registerResult = await api.registerFcmToken(
      { token: "abcdabcdabcdabcd", appSurface: "member_app", deviceInfo: "Pixel" },
      authContext,
    );
    expect(registerResult.success).toBe(true);
    expect(mockRegisterFcmToken).toHaveBeenCalled();

    const unregisterResult = await api.unregisterFcmToken(
      { token: "abcdabcdabcdabcd", reason: "logout" },
      authContext,
    );
    expect(unregisterResult.success).toBe(true);
    expect(unregisterResult.affected).toBe(1);
    expect(mockUnregisterFcmToken).toHaveBeenCalled();
  });

  test("acknowledgeDeletionCleanup returns completion status", async () => {
    const result = await api.acknowledgeDeletionCleanup(
      { surface: "member_app", details: { cacheCleared: true } },
      authContext,
    );

    expect(result.success).toBe(true);
    expect(result.completed).toBe(true);
    expect(mockAcknowledgeClientCleanup).toHaveBeenCalledWith(
      expect.any(Object),
      "user-1",
      "member_app",
      { cacheCleared: true },
    );
  });
});
