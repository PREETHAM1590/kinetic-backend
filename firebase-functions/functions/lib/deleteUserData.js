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
exports.deleteUserData = void 0;
const functions = __importStar(require("firebase-functions"));
const admin = __importStar(require("firebase-admin"));
/**
 * Server-side GDPR/DPDP right-to-erasure handler.
 * Deletes all Firestore data owned by the calling user before
 * the client deletes the Firebase Auth account.
 *
 * Called from the Android client via Firebase Functions callable.
 */
exports.deleteUserData = functions.https.onCall(async (_data, context) => {
    var _a, _b;
    if (!context.auth) {
        throw new functions.https.HttpsError("unauthenticated", "Must be authenticated");
    }
    const uid = context.auth.uid;
    const db = admin.firestore();
    // Resolve gymIds reliably.
    // Member documents use the UID as the document ID (no uid field), so
    // collectionGroup queries on a uid field will never match them.
    // Canonical path: read the gymIds array written on every booking.
    // Fallback: single gymId field (legacy, written before array migration).
    const gymIds = new Set();
    const userSnap = await db.collection("users").doc(uid).get();
    const userData = (_a = userSnap.data()) !== null && _a !== void 0 ? _a : {};
    const profileGymIds = (_b = userData.gymIds) !== null && _b !== void 0 ? _b : (userData.gymId ? [userData.gymId] : []);
    profileGymIds.forEach(id => gymIds.add(id));
    const deleteSubcollections = async (docRef) => {
        const collections = await docRef.listCollections();
        await Promise.all(collections.map(async (col) => {
            const docs = await col.get();
            await Promise.all(docs.docs.map(async (d) => {
                await deleteSubcollections(d.ref);
                await d.ref.delete();
            }));
        }));
    };
    const tasks = [];
    // Delete users/{uid} and all subcollections
    tasks.push(deleteSubcollections(userSnap.ref).then(() => userSnap.ref.delete()));
    // Delete gym member records — document ID is the uid (direct path lookup)
    for (const gymId of gymIds) {
        const memberRef = db.collection("gyms").doc(gymId).collection("members").doc(uid);
        tasks.push(memberRef.get().then(snap => {
            if (!snap.exists)
                return;
            return deleteSubcollections(memberRef).then(() => memberRef.delete());
        }));
    }
    // Delete conversations where user is a participant
    const convQuery = await db.collection("conversations")
        .where("participants", "array-contains", uid)
        .get();
    convQuery.docs.forEach(doc => {
        tasks.push(deleteSubcollections(doc.ref).then(() => doc.ref.delete()));
    });
    // Delete chat key material stored separately from conversation ciphertext
    const userKeysRef = db.collection("user_keys").doc(uid);
    const userKeysSnap = await userKeysRef.get();
    if (userKeysSnap.exists) {
        tasks.push(deleteSubcollections(userKeysRef).then(() => userKeysRef.delete()));
    }
    await Promise.all(tasks);
    // Audit log (written last — survives even if earlier tasks partially fail)
    await db.collection("audit_logs").add({
        action: "account_deletion",
        uid,
        timestamp: Date.now(),
        status: "firestore_erased",
        gymIds: Array.from(gymIds),
    });
    return { success: true };
});
//# sourceMappingURL=deleteUserData.js.map