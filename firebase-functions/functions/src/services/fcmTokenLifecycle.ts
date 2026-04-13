import * as admin from "firebase-admin";
import { createHash } from "crypto";
import { ttlTimestampFor } from "./ttlPolicies";

export type AppSurface = "member_app" | "trainer_app" | "admin_web";

export interface RegisterFcmTokenInput {
  uid: string;
  token: string;
  appSurface: AppSurface;
  deviceInfo?: string;
}

export interface UnregisterFcmTokenInput {
  uid: string;
  token?: string;
  reason: "logout" | "account_deletion" | "token_refresh";
}

function hashToken(token: string): string {
  return createHash("sha256").update(token).digest("hex");
}

function tokenRegistryRef(db: admin.firestore.Firestore, token: string) {
  return db.collection("fcm_token_registry").doc(hashToken(token));
}

export async function registerFcmToken(
  db: admin.firestore.Firestore,
  input: RegisterFcmTokenInput,
): Promise<void> {
  const now = Date.now();
  const ref = tokenRegistryRef(db, input.token);

  await ref.set(
    {
      uid: input.uid,
      tokenHash: ref.id,
      token: input.token,
      appSurface: input.appSurface,
      deviceInfo: input.deviceInfo ?? null,
      status: "active",
      registeredAt: now,
      updatedAt: now,
      expiresAt: ttlTimestampFor("sessionLogs", now),
    },
    { merge: true },
  );

  await db
    .collection("users")
    .doc(input.uid)
    .collection("profile")
    .doc("data")
    .set(
      {
        fcmToken: input.token,
        fcmTokenUpdatedAt: now,
      },
      { merge: true },
    );
}

export async function unregisterFcmToken(
  db: admin.firestore.Firestore,
  input: UnregisterFcmTokenInput,
): Promise<number> {
  const now = Date.now();

  if (input.token) {
    const ref = tokenRegistryRef(db, input.token);
    await ref.set(
      {
        uid: input.uid,
        tokenHash: ref.id,
        status: "inactive",
        unregisteredAt: now,
        reason: input.reason,
        updatedAt: now,
        expiresAt: ttlTimestampFor("sessionLogs", now),
      },
      { merge: true },
    );

    await db
      .collection("users")
      .doc(input.uid)
      .collection("profile")
      .doc("data")
      .set(
        {
          fcmToken: admin.firestore.FieldValue.delete(),
          fcmTokenUpdatedAt: now,
        },
        { merge: true },
      );

    return 1;
  }

  const activeTokens = await db
    .collection("fcm_token_registry")
    .where("uid", "==", input.uid)
    .where("status", "==", "active")
    .limit(25)
    .get();

  if (activeTokens.empty) {
    return 0;
  }

  const batch = db.batch();
  for (const doc of activeTokens.docs) {
    batch.set(
      doc.ref,
      {
        status: "inactive",
        unregisteredAt: now,
        reason: input.reason,
        updatedAt: now,
        expiresAt: ttlTimestampFor("sessionLogs", now),
      },
      { merge: true },
    );
  }
  await batch.commit();

  await db
    .collection("users")
    .doc(input.uid)
    .collection("profile")
    .doc("data")
    .set(
      {
        fcmToken: admin.firestore.FieldValue.delete(),
        fcmTokenUpdatedAt: now,
      },
      { merge: true },
    );

  return activeTokens.size;
}
