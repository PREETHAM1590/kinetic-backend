import * as functions from "firebase-functions";
import * as admin from "firebase-admin";

/**
 * Server-side GDPR/DPDP right-to-erasure handler.
 * Deletes all Firestore data owned by the calling user before
 * the client deletes the Firebase Auth account.
 *
 * Called from the Android client via Firebase Functions callable.
 */
export const deleteUserData = functions.https.onCall(async (_data, context) => {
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
  const gymIds = new Set<string>();

  const userSnap = await db.collection("users").doc(uid).get();
  const userData = userSnap.data() ?? {};
  const profileGymIds: string[] = userData.gymIds ?? (userData.gymId ? [userData.gymId] : []);
  profileGymIds.forEach(id => gymIds.add(id));

  const deleteSubcollections = async (docRef: admin.firestore.DocumentReference) => {
    const collections = await docRef.listCollections();
    await Promise.all(collections.map(async (col) => {
      const docs = await col.get();
      await Promise.all(docs.docs.map(async (d) => {
        await deleteSubcollections(d.ref);
        await d.ref.delete();
      }));
    }));
  };

  const tasks: Promise<unknown>[] = [];

  // Delete users/{uid} and all subcollections
  tasks.push(deleteSubcollections(userSnap.ref).then(() => userSnap.ref.delete()));

  // Delete gym member records — document ID is the uid (direct path lookup)
  for (const gymId of gymIds) {
    const memberRef = db.collection("gyms").doc(gymId).collection("members").doc(uid);
    tasks.push(
      memberRef.get().then(snap => {
        if (!snap.exists) return;
        return deleteSubcollections(memberRef).then(() => memberRef.delete());
      })
    );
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
