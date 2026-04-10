import * as functions from "firebase-functions";
import * as admin from "firebase-admin";
import { z } from "zod";
import { lookupIFCT } from "./services/ifct";
import { estimateNutritionWithGemini } from "./services/gemini";
import { NutritionData } from "./types";

const CACHE_TTL_MS = 30 * 24 * 60 * 60 * 1000; // 30 days

const QuerySchema = z.object({
  dish: z.string().min(1).max(100),
  state: z.string().min(1).max(100),
  district: z.string().min(1).max(100),
  lang: z.string().optional().default("en"),
});

export const getNutrition = functions.https.onRequest(async (req, res) => {
  if (req.method !== "GET") {
    res.status(405).json({ error: "Method not allowed" });
    return;
  }

  // Verify Firebase ID token
  const authHeader = req.headers.authorization;
  if (!authHeader?.startsWith("Bearer ")) {
    res.status(401).json({ error: "Missing authorization token" });
    return;
  }
  try {
    await admin.auth().verifyIdToken(authHeader.split("Bearer ")[1]);
  } catch {
    res.status(401).json({ error: "Invalid or expired token" });
    return;
  }

  const parsed = QuerySchema.safeParse(req.query);
  if (!parsed.success) {
    res.status(400).json({ error: "Invalid query parameters", details: parsed.error.issues });
    return;
  }

  const { dish, state, district } = parsed.data;
  const cacheKey = `${dish.toLowerCase().replace(/\s+/g, "_")}_${district.toLowerCase().replace(/\s+/g, "_")}`;

  const db = admin.firestore();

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
