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

  // Find which gym the user belongs to (may not exist if signup incomplete)
  const membersQuery = await db.collectionGroup("members").where("uid", "==", uid).get();
  const gymIds: string[] = [];
  membersQuery.docs.forEach(doc => {
    const gymId = doc.ref.parent.parent?.id;
    if (gymId) gymIds.push(gymId);
  });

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
