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
exports.storeChatMessage = void 0;
const functions = __importStar(require("firebase-functions"));
const admin = __importStar(require("firebase-admin"));
const zod_1 = require("zod");
const ChatMessageSchema = zod_1.z.object({
    fromUserId: zod_1.z.string().min(1).max(128),
    toUserId: zod_1.z.string().min(1).max(128),
    gymId: zod_1.z.string().min(1).max(128),
    ciphertextBase64: zod_1.z.string().min(1).max(65536), // max ~48KB encrypted message
    timestamp: zod_1.z.number().int().positive(),
});
exports.storeChatMessage = functions.https.onRequest(async (req, res) => {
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
    const parsed = ChatMessageSchema.safeParse(req.body);
    if (!parsed.success) {
        res.status(400).json({ error: "Invalid request", details: parsed.error.issues });
        return;
    }
    const { fromUserId, toUserId, gymId, ciphertextBase64, timestamp } = parsed.data;
    // Enforce token UID matches fromUserId — prevents message spoofing
    if (decodedToken.uid !== fromUserId) {
        res.status(403).json({ error: "Token does not match fromUserId" });
        return;
    }
    const db = admin.firestore();
    // Validate participants: members live in gyms/{gymId}/members, trainers in gyms/{gymId}/trainers
    const [fromAsMember, fromAsTrainer, toAsMember, toAsTrainer] = await Promise.all([
        db.collection("gyms").doc(gymId).collection("members").doc(fromUserId).get(),
        db.collection("gyms").doc(gymId).collection("trainers").doc(fromUserId).get(),
        db.collection("gyms").doc(gymId).collection("members").doc(toUserId).get(),
        db.collection("gyms").doc(gymId).collection("trainers").doc(toUserId).get(),
    ]);
    const fromDoc = fromAsMember.exists ? fromAsMember : fromAsTrainer.exists ? fromAsTrainer : null;
    const toDoc = toAsMember.exists ? toAsMember : toAsTrainer.exists ? toAsTrainer : null;
    if (!fromDoc || !toDoc) {
        res.status(404).json({ error: "One or both users not found in gym" });
        return;
    }
    const fromIsTrainer = !fromAsMember.exists && fromAsTrainer.exists;
    const toIsTrainer = !toAsMember.exists && toAsTrainer.exists;
    const fromData = fromDoc.data();
    const toData = toDoc.data();
    // Validate trainer-member relationship
    const hasRelationship = 
    // Member messaging their assigned trainer
    (!fromIsTrainer && toIsTrainer && fromData.trainerId === toUserId) ||
        // Trainer messaging their assigned member
        (fromIsTrainer && !toIsTrainer && toData.trainerId === fromUserId) ||
        // Trainer-to-trainer communication
        (fromIsTrainer && toIsTrainer);
    if (!hasRelationship) {
        res.status(403).json({ error: "No trainer relationship between users" });
        return;
    }
    // Store ONLY ciphertext — server never decrypts
    const conversationId = [fromUserId, toUserId].sort().join("_");
    const batch = db.batch();
    // Symmetric top-level collection — both participants can read
    const symMsgRef = db.collection("conversations").doc(conversationId).collection("messages").doc();
    batch.set(symMsgRef, {
        ciphertextBase64, // E2E encrypted — server cannot read this
        timestamp,
        fromUserId,
        toUserId,
    });
    // Symmetric conversation metadata at top level
    const symConvRef = db.collection("conversations").doc(conversationId);
    batch.set(symConvRef, {
        participants: [fromUserId, toUserId],
        gymId,
        lastMessageAt: timestamp,
    }, { merge: true });
    // Conversation metadata under sender's path (correct collection per role)
    const fromConvRef = fromIsTrainer
        ? db.collection("gyms").doc(gymId).collection("trainers").doc(fromUserId).collection("conversations").doc(conversationId)
        : db.collection("users").doc(fromUserId).collection("messages").doc(conversationId);
    batch.set(fromConvRef, {
        participants: [fromUserId, toUserId],
        lastMessageAt: timestamp,
        conversationRef: `conversations/${conversationId}`,
    }, { merge: true });
    // Conversation metadata under recipient's path (was missing — this caused the asymmetry)
    const toConvRef = toIsTrainer
        ? db.collection("gyms").doc(gymId).collection("trainers").doc(toUserId).collection("conversations").doc(conversationId)
        : db.collection("users").doc(toUserId).collection("messages").doc(conversationId);
    batch.set(toConvRef, {
        participants: [fromUserId, toUserId],
        lastMessageAt: timestamp,
        conversationRef: `conversations/${conversationId}`,
    }, { merge: true });
    await batch.commit();
    const messageId = symMsgRef.id;
    // Send FCM push notification (no content — just a "new message" ping)
    const toUserDoc = await db.collection("users").doc(toUserId).collection("profile").doc("data").get();
    const fcmToken = toUserDoc.exists ? (_a = toUserDoc.data()) === null || _a === void 0 ? void 0 : _a.fcmToken : null;
    if (fcmToken) {
        const messaging = admin.messaging();
        await messaging.send({
            token: fcmToken,
            data: {
                type: "NEW_MESSAGE",
                fromUserId,
                conversationId,
                // No message content in notification
            },
            android: {
                priority: "high",
                notification: {
                    title: "New message",
                    body: "You have a new encrypted message",
                },
            },
        });
    }
    res.status(201).json({ messageId, conversationId });
});
//# sourceMappingURL=chat.js.map