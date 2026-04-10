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
    if (!context.auth) {
        throw new functions.https.HttpsError("unauthenticated", "Must be authenticated");
    }
    const uid = context.auth.uid;
    const db = admin.firestore();
    // Find which gym the user belongs to (may not exist if signup incomplete)
    const membersQuery = await db.collectionGroup("members").where("uid", "==", uid).get();
    const gymIds = [];
    membersQuery.docs.forEach(doc => {
        var _a;
        const gymId = (_a = doc.ref.parent.parent) === null || _a === void 0 ? void 0 : _a.id;
        if (gymId)
            gymIds.push(gymId);
    });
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
    const userRef = db.collection("users").doc(uid);
    tasks.push(deleteSubcollections(userRef).then(() => userRef.delete()));
    // Delete gym member records
    for (const gymId of gymIds) {
        const memberRef = db.collection("gyms").doc(gymId).collection("members").doc(uid);
        tasks.push(deleteSubcollections(memberRef).then(() => memberRef.delete()));
    }
    // Delete conversations where user is a participant
    const convQuery = await db.collection("conversations")
        .where("participants", "array-contains", uid)
        .get();
    convQuery.docs.forEach(doc => {
        tasks.push(deleteSubcollections(doc.ref).then(() => doc.ref.delete()));
    });
    await Promise.all(tasks);
    // Audit log
    await db.collection("audit_logs").add({
        action: "account_deletion",
        uid,
        timestamp: Date.now(),
        status: "firestore_erased",
    });
    return { success: true };
});
//# sourceMappingURL=deleteUserData.js.map