import * as admin from "firebase-admin";

// Mock firebase-admin
jest.mock("firebase-admin", () => ({
  apps: [],
  initializeApp: jest.fn(),
  firestore: jest.fn(() => ({
    collection: jest.fn(() => ({
      doc: jest.fn(() => ({
        get: jest.fn().mockResolvedValue({ exists: false }),
        set: jest.fn().mockResolvedValue(undefined),
      })),
    })),
  })),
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
