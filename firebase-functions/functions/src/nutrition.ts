import * as functions from "firebase-functions";
import { z } from "zod";
import { lookupIFCT } from "./services/ifct";
import { estimateNutritionWithGemini } from "./services/gemini";
import { NutritionData } from "./types";
import { withRequestBoundary } from "./middleware/requestBoundary";

const CACHE_TTL_MS = 30 * 24 * 60 * 60 * 1000; // 30 days
const FUNCTION_OPTIONS: functions.RuntimeOptions = { maxInstances: 20 };

const QuerySchema = z.object({
  dish: z.string().min(1).max(100),
  state: z.string().min(1).max(100),
  district: z.string().min(1).max(100),
  lang: z.string().optional().default("en"),
});

function normalizeCacheKeyPart(value: string): string {
  return value.trim().toLowerCase().replace(/\s+/g, "_");
}

export function buildNutritionCacheKey(
  dish: string,
  state: string,
  district: string,
): string {
  return `${normalizeCacheKeyPart(dish)}_${normalizeCacheKeyPart(state)}_${normalizeCacheKeyPart(district)}`;
}

export const getNutrition = functions.runWith(FUNCTION_OPTIONS).https.onRequest(async (req, res) => {
  const boundary = await withRequestBoundary(req, res, {
    route: "nutrition.getNutrition",
    method: "GET",
    payloadSource: "query",
    schema: QuerySchema,
    invalidRequestMessage: "Invalid query parameters",
    buildTelemetry: (payload) => ({
      gymId: null,
      conversationId: null,
    }),
  });
  if (!boundary) {
    return;
  }

  const { dish, state, district } = boundary.payload;
  const cacheKey = buildNutritionCacheKey(dish, state, district);

  const db = boundary.db;

  // Check cache
  const cacheRef = db.collection("nutrition_cache").doc(cacheKey);
  const cacheDoc = await cacheRef.get();

  if (cacheDoc.exists) {
    const cached = cacheDoc.data() as NutritionData;
    if (Date.now() - cached.last_updated < CACHE_TTL_MS) {
      res.status(200).json(cached);
      return;
    }
  }

  // IFCT lookup
  const baseValues = await lookupIFCT(dish);

  // Gemini estimation with regional adjustment
  const nutritionData = await estimateNutritionWithGemini(dish, baseValues, state, district);

  const result: NutritionData = {
    dish,
    district,
    state,
    ...(nutritionData as any),
    last_updated: Date.now(),
    source: baseValues ? "IFCT" : "GEMINI",
  };

  // Cache it (using admin SDK, bypasses security rules)
  await cacheRef.set(result);

  res.status(200).json(result);
});