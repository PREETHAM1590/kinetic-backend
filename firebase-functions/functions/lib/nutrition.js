"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || (function () {
    var ownKeys = function(o) {
        ownKeys = Object.getOwnPropertyNames || function (o) {
            var ar = [];
            for (var k in o) if (Object.prototype.hasOwnProperty.call(o, k)) ar[ar.length] = k;
            return ar;
        };
        return ownKeys(o);
    };
    return function (mod) {
        if (mod && mod.__esModule) return mod;
        var result = {};
        if (mod != null) for (var k = ownKeys(mod), i = 0; i < k.length; i++) if (k[i] !== "default") __createBinding(result, mod, k[i]);
        __setModuleDefault(result, mod);
        return result;
    };
})();
Object.defineProperty(exports, "__esModule", { value: true });
exports.getNutrition = void 0;
const functions = __importStar(require("firebase-functions"));
const admin = __importStar(require("firebase-admin"));
const zod_1 = require("zod");
const ifct_1 = require("./services/ifct");
const gemini_1 = require("./services/gemini");
const CACHE_TTL_MS = 30 * 24 * 60 * 60 * 1000; // 30 days
const QuerySchema = zod_1.z.object({
    dish: zod_1.z.string().min(1).max(100),
    state: zod_1.z.string().min(1).max(100),
    district: zod_1.z.string().min(1).max(100),
    lang: zod_1.z.string().optional().default("en"),
});
exports.getNutrition = functions.https.onRequest(async (req, res) => {
    if (req.method !== "GET") {
        res.status(405).json({ error: "Method not allowed" });
        return;
    }
    // Verify Firebase ID token
    const authHeader = req.headers.authorization;
    if (!(authHeader === null || authHeader === void 0 ? void 0 : authHeader.startsWith("Bearer "))) {
        res.status(401).json({ error: "Missing authorization token" });
        return;
    }
    try {
        await admin.auth().verifyIdToken(authHeader.split("Bearer ")[1]);
    }
    catch {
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
        const cached = cacheDoc.data();
        if (Date.now() - cached.last_updated < CACHE_TTL_MS) {
            res.status(200).json(cached);
            return;
        }
    }
    // IFCT lookup
    const baseValues = await (0, ifct_1.lookupIFCT)(dish);
    // Gemini estimation with regional adjustment
    const nutritionData = await (0, gemini_1.estimateNutritionWithGemini)(dish, baseValues, state, district);
    const result = {
        dish,
        district,
        state,
        ...nutritionData,
        last_updated: Date.now(),
        source: baseValues ? "IFCT" : "GEMINI",
    };
    // Cache it (using admin SDK, bypasses security rules)
    await cacheRef.set(result);
    res.status(200).json(result);
});
//# sourceMappingURL=nutrition.js.map