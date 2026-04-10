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
exports.manageMembership = void 0;
const functions = __importStar(require("firebase-functions"));
const admin = __importStar(require("firebase-admin"));
const zod_1 = require("zod");
const razorpay_1 = require("./services/razorpay");
const audit_1 = require("./services/audit");
const types_1 = require("./types");
const MembershipSchema = zod_1.z.object({
    gymId: zod_1.z.string().min(1),
    userId: zod_1.z.string().min(1),
    action: zod_1.z.enum(["PAUSE", "RESUME", "RENEW", "UPGRADE"]),
    targetTier: zod_1.z.string().optional(),
    pauseUntilMs: zod_1.z.number().optional(),
});
const TIER_PRICES_PAISE = {
    [types_1.MembershipTier.BASIC]: 49900,
    [types_1.MembershipTier.STANDARD]: 99900,
    [types_1.MembershipTier.PREMIUM]: 149900,
    [types_1.MembershipTier.ELITE]: 199900,
};
exports.manageMembership = functions.https.onRequest(async (req, res) => {
    var _a;
    if (req.method !== "POST") {
        res.status(405).json({ error: "Method not allowed" });
        return;
    }
    // Verify Firebase ID token
    const authHeader = req.headers.authorization;
    if (!(authHeader === null || authHeader === void 0 ? void 0 : authHeader.startsWith("Bearer "))) {
        res.status(401).json({ error: "Missing authorization token" });
        return;
    }
    let decodedToken;
    try {
        decodedToken = await admin.auth().verifyIdToken(authHeader.split("Bearer ")[1]);
    }
    catch {
        res.status(401).json({ error: "Invalid or expired token" });
        return;
    }
    const parsed = MembershipSchema.safeParse(req.body);
    if (!parsed.success) {
        res.status(400).json({ error: "Invalid request", details: parsed.error.issues });
        return;
    }
    const { gymId, userId, action, targetTier, pauseUntilMs } = parsed.data;
    // Enforce token UID matches userId
    if (decodedToken.uid !== userId) {
        res.status(403).json({ error: "Token does not match userId" });
        return;
    }
    const db = admin.firestore();
    const memberRef = db.collection("gyms").doc(gymId).collection("members").doc(userId);
    const memberDoc = await memberRef.get();
    if (!memberDoc.exists) {
        res.status(404).json({ error: "Member not found" });
        return;
    }
    switch (action) {
        case "PAUSE": {
            if (!pauseUntilMs) {
                res.status(400).json({ error: "pauseUntilMs required for PAUSE action" });
                return;
            }
            await memberRef.update({ pausedUntilMs: pauseUntilMs });
            await (0, audit_1.auditLog)({ action: "membership_changed", uid: userId, gymId, metadata: { action: action } });
            res.status(200).json({ status: "PAUSED", pausedUntilMs: pauseUntilMs });
            break;
        }
        case "RESUME": {
            await memberRef.update({ pausedUntilMs: admin.firestore.FieldValue.delete() });
            await (0, audit_1.auditLog)({ action: "membership_changed", uid: userId, gymId, metadata: { action: action } });
            res.status(200).json({ status: "ACTIVE" });
            break;
        }
        case "RENEW": {
            const memberData = memberDoc.data();
            const tier = (memberData.membershipTier || types_1.MembershipTier.BASIC).toLowerCase();
            const amountInPaise = (_a = TIER_PRICES_PAISE[tier]) !== null && _a !== void 0 ? _a : TIER_PRICES_PAISE[types_1.MembershipTier.BASIC];
            const order = await (0, razorpay_1.createOrder)(amountInPaise, `renew_${gymId}_${userId}_${Date.now()}`, {
                gymId, userId, action: "RENEW", tier,
            });
            res.status(200).json({ status: "PAYMENT_REQUIRED", razorpayOrderId: order.id, amount: amountInPaise });
            break;
        }
        case "UPGRADE": {
            const normalizedTier = targetTier === null || targetTier === void 0 ? void 0 : targetTier.toLowerCase();
            if (!normalizedTier || !TIER_PRICES_PAISE[normalizedTier]) {
                res.status(400).json({ error: "Valid targetTier required for UPGRADE" });
                return;
            }
            const amountInPaise = TIER_PRICES_PAISE[normalizedTier];
            const order = await (0, razorpay_1.createOrder)(amountInPaise, `upgrade_${gymId}_${userId}_${Date.now()}`, {
                gymId, userId, action: "UPGRADE", targetTier: normalizedTier,
            });
            res.status(200).json({ status: "PAYMENT_REQUIRED", razorpayOrderId: order.id, amount: amountInPaise });
            break;
        }
        default:
            res.status(400).json({ error: "Unknown action" });
    }
});
//# sourceMappingURL=membership.js.map