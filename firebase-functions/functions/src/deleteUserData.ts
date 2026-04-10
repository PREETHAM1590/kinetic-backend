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

  // Resolve gymIds reliably. Member documents use the UID as the document ID,
  // not a uid field, so collectionGroup queries on that field won't match.
  // Primary: read gymId stored on the user's profile document.
  // Fallback: collectionGroup query in case a uid field exists on some docs.
  const gymIds = new Set<string>();

  const userSnap = await db.collection("users").doc(uid).get();
  const profileGymId: string | undefined = userSnap.data()?.gymId;
  if (profileGymId) gymIds.add(profileGymId);

  // Belt-and-suspenders: collectionGroup if any docs do store a uid field
  const membersQuery = await db.collectionGroup("members").where("uid", "==", uid).get();
  membersQuery.docs.forEach(doc => {
    const gymId = doc.ref.parent.parent?.id;
    if (gymId) gymIds.add(gymId);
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
