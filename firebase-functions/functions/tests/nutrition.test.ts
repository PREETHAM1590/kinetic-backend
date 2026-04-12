import * as admin from "firebase-admin";

const mockLoggerInfo = jest.fn();
const mockLoggerError = jest.fn();
const mockVerifyIdToken = jest.fn().mockResolvedValue({ uid: "user1" });
const mockVerifyAppCheck = jest.fn().mockResolvedValue({ appId: "app-1" });

// Mock firebase-admin
jest.mock("firebase-admin", () => ({
  apps: [],
  initializeApp: jest.fn(),
  auth: jest.fn(() => ({
    verifyIdToken: mockVerifyIdToken,
  })),
  appCheck: jest.fn(() => ({
    verifyToken: mockVerifyAppCheck,
  })),
  firestore: jest.fn(() => ({
    collection: jest.fn(() => ({
      doc: jest.fn(() => ({
        get: jest.fn().mockResolvedValue({ exists: false }),
        set: jest.fn().mockResolvedValue(undefined),
      })),
    })),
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

// Mock Gemini service
jest.mock("../src/services/gemini", () => ({
  estimateNutritionWithGemini: jest.fn().mockResolvedValue({
    calories: 130,
    protein_g: 2.7,
    carbs_g: 28.1,
    fat_g: 0.3,
    fiber_g: 0.2,
    portion_size_g: 150,
    region_note: "Standard preparation",
  }),
}));

describe("Nutrition IFCT Seed Data", () => {
  const { IFCT_SEED_DATA } = require("../src/services/ifct");

  test("has at least 40 dishes", () => {
    expect(Object.keys(IFCT_SEED_DATA).length).toBeGreaterThanOrEqual(40);
  });

  test("rice has valid nutrition data", () => {
    const rice = IFCT_SEED_DATA["rice"] as any;
    expect(rice.calories).toBeGreaterThan(0);
    expect(rice.protein_g).toBeGreaterThan(0);
    expect(rice.carbs_g).toBeGreaterThan(0);
  });

  test("all dishes have required fields", () => {
    for (const [dish, data] of Object.entries(IFCT_SEED_DATA) as [string, any][]) {
      expect(data).toHaveProperty("calories");
      expect(data).toHaveProperty("protein_g");
      expect(data).toHaveProperty("carbs_g");
      expect(data).toHaveProperty("fat_g");
      expect(data).toHaveProperty("fiber_g");
      expect(data).toHaveProperty("portion_size_g");
      expect(data.calories).toBeGreaterThan(0);
    }
  });
});

describe("Nutrition cache key", () => {
  const { buildNutritionCacheKey } = require("../src/nutrition");

  test("separates entries by state and district", () => {
    const maharashtraKey = buildNutritionCacheKey("poha", "maharashtra", "pune");
    const gujaratKey = buildNutritionCacheKey("poha", "gujarat", "pune");
    expect(maharashtraKey).not.toBe(gujaratKey);
  });

  test("normalizes case and whitespace", () => {
    const normalized = buildNutritionCacheKey("Masala Dosa", "Tamil Nadu", "Chennai");
    const withSpaces = buildNutritionCacheKey("  masala    dosa  ", " tamil   nadu ", " chennai ");
    expect(normalized).toBe(withSpaces);
  });
});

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

describe("getNutrition boundary behavior", () => {
  let getNutrition: Function;

  beforeEach(() => {
    jest.resetModules();
    jest.clearAllMocks();
    mockLoggerInfo.mockClear();
    mockLoggerError.mockClear();
    getNutrition = require("../src/nutrition").getNutrition;
  });

  test("returns 401 with standardized code when App Check token is missing", async () => {
    const req: any = {
      method: "GET",
      headers: {
        authorization: "Bearer valid-token",
      },
      query: {
        dish: "poha",
        state: "maharashtra",
        district: "pune",
      },
      get: jest.fn((name: string) => {
        if (name.toLowerCase() === "x-request-id") {
          return "nutrition-req-1";
        }
        return undefined;
      }),
    };
    const res = makeRes();

    await getNutrition(req, res);

    expect(res._status).toBe(401);
    expect(res._body).toEqual(expect.objectContaining({
      error: "Missing App Check token",
      code: "MISSING_APP_CHECK_TOKEN",
    }));
    expect(mockLoggerInfo).toHaveBeenCalledWith(
      "request_boundary_denied",
      expect.objectContaining({
        route: "nutrition.getNutrition",
        code: "MISSING_APP_CHECK_TOKEN",
      })
    );
  });
});