import * as admin from "firebase-admin";
import * as functions from "firebase-functions";
import { z } from "zod";
import { auditLog } from "./services/audit";
import { acknowledgeClientCleanup, ClientSurface } from "./services/deletionStatus";
import { registerFcmToken as registerFcmTokenService, unregisterFcmToken as unregisterFcmTokenService } from "./services/fcmTokenLifecycle";
import { ttlTimestampFor } from "./services/ttlPolicies";

const ConsentUpdateSchema = z.object({
  analyticsEnabled: z.boolean().optional(),
  marketingEnabled: z.boolean().optional(),
  crashReportingEnabled: z.boolean().optional(),
  source: z.enum(["signup", "settings_change", "privacy_request", "admin_support"]).optional(),
  version: z.number().int().positive().optional(),
}).refine(
  (value) => value.analyticsEnabled != null
    || value.marketingEnabled != null
    || value.crashReportingEnabled != null,
  "At least one consent preference must be provided",
);

const ExportRequestSchema = z.object({
  format: z.enum(["json", "csv"]).default("json"),
});

const ExportStatusSchema = z.object({
  exportId: z.string().min(1),
});

const RegisterFcmTokenSchema = z.object({
  token: z.string().min(16).max(4096),
  appSurface: z.enum(["member_app", "trainer_app", "admin_web"]),
  deviceInfo: z.string().max(512).optional(),
});

const UnregisterFcmTokenSchema = z.object({
  token: z.string().min(16).max(4096).optional(),
  reason: z.enum(["logout", "account_deletion", "token_refresh"]).default("logout"),
});

const CleanupAckSchema = z.object({
  surface: z.enum(["member_app", "trainer_app"]),
  details: z.record(z.unknown()).optional(),
});

function requireAuthAndAppCheck(context: functions.https.CallableContext): string {
  if (!context.auth) {
    throw new functions.https.HttpsError("unauthenticated", "Must be authenticated");
  }
  if (!context.app) {
    throw new functions.https.HttpsError("failed-precondition", "App Check token is required");
  }
  return context.auth.uid;
}

function parseOrThrow<T>(schema: z.ZodType<T>, data: unknown, message: string): T {
  const parsed = schema.safeParse(data);
  if (!parsed.success) {
    throw new functions.https.HttpsError("invalid-argument", message, parsed.error.issues);
  }
  return parsed.data;
}

function toPlainDocs(snapshot: admin.firestore.QuerySnapshot): Record<string, unknown>[] {
  return snapshot.docs.map((doc) => ({ id: doc.id, ...doc.data() }));
}

async function safeQuery(
  run: () => Promise<admin.firestore.QuerySnapshot>,
): Promise<Record<string, unknown>[]> {
  try {
    const snap = await run();
    return toPlainDocs(snap);
  } catch {
    return [];
  }
}

function toCsv(exportPayload: Record<string, unknown>): string {
  const lines: string[] = ["section,key,value"];

  const pushRows = (section: string, value: unknown) => {
    if (Array.isArray(value)) {
      value.forEach((item, index) => {
        lines.push(`${section},row_${index},${JSON.stringify(item).replace(/\"/g, "''")}`);
      });
      return;
    }

    if (value && typeof value === "object") {
      Object.entries(value as Record<string, unknown>).forEach(([key, item]) => {
        lines.push(`${section},${key},${JSON.stringify(item).replace(/\"/g, "''")}`);
      });
      return;
    }

    lines.push(`${section},value,${JSON.stringify(value ?? null).replace(/\"/g, "''")}`);
  };

  Object.entries(exportPayload).forEach(([section, value]) => pushRows(section, value));
  return lines.join("\n");
}

async function buildUserExport(db: admin.firestore.Firestore, uid: string): Promise<Record<string, unknown>> {
  const [
    userDoc,
    userProfileDoc,
    memberDocs,
    trainerDocs,
    bookingDocs,
    chatDocs,
    auditDocs,
    consentDoc,
    consentHistory,
  ] = await Promise.all([
    db.collection("users").doc(uid).get(),
    db.collection("users").doc(uid).collection("profile").doc("data").get(),
    safeQuery(() => db.collectionGroup("members")
      .where(admin.firestore.FieldPath.documentId(), "==", uid)
      .limit(200)
      .get()),
    safeQuery(() => db.collectionGroup("trainers")
      .where(admin.firestore.FieldPath.documentId(), "==", uid)
      .limit(200)
      .get()),
    safeQuery(() => db.collectionGroup("bookings")
      .where("userId", "==", uid)
      .limit(500)
      .get()),
    safeQuery(() => db.collection("conversations")
      .where("participants", "array-contains", uid)
      .limit(500)
      .get()),
    safeQuery(() => db.collection("audit_logs")
      .where("uid", "==", uid)
      .limit(500)
      .get()),
    db.collection("users").doc(uid).collection("privacy").doc("consent").get(),
    safeQuery(() => db.collection("users").doc(uid)
      .collection("privacy")
      .doc("consent")
      .collection("history")
      .orderBy("changedAt", "desc")
      .limit(100)
      .get()),
  ]);

  return {
    generatedAt: new Date().toISOString(),
    uid,
    user: userDoc.exists ? userDoc.data() : null,
    profile: userProfileDoc.exists ? userProfileDoc.data() : null,
    memberships: memberDocs,
    trainerRecords: trainerDocs,
    bookings: bookingDocs,
    conversations: chatDocs,
    auditLogs: auditDocs,
    consent: consentDoc.exists ? consentDoc.data() : null,
    consentHistory,
  };
}

export const updateUserConsent = functions.https.onCall(async (data, context) => {
  const uid = requireAuthAndAppCheck(context);
  const payload = parseOrThrow(ConsentUpdateSchema, data, "Invalid consent payload");

  const db = admin.firestore();
  const now = Date.now();
  const consentRef = db.collection("users").doc(uid).collection("privacy").doc("consent");
  const previous = await consentRef.get();
  const previousData = (previous.data() ?? {}) as Record<string, unknown>;

  const nextData = {
    analyticsEnabled: payload.analyticsEnabled ?? (previousData.analyticsEnabled as boolean | undefined) ?? false,
    marketingEnabled: payload.marketingEnabled ?? (previousData.marketingEnabled as boolean | undefined) ?? false,
    crashReportingEnabled: payload.crashReportingEnabled ?? (previousData.crashReportingEnabled as boolean | undefined) ?? true,
    version: payload.version ?? (previousData.version as number | undefined) ?? 1,
    source: payload.source ?? "settings_change",
    updatedAt: now,
    expiresAt: ttlTimestampFor("consentRecords", now),
  };

  await consentRef.set(nextData, { merge: true });
  await consentRef.collection("history").add({
    changedAt: now,
    previous: {
      analyticsEnabled: previousData.analyticsEnabled ?? null,
      marketingEnabled: previousData.marketingEnabled ?? null,
      crashReportingEnabled: previousData.crashReportingEnabled ?? null,
      version: previousData.version ?? null,
    },
    next: {
      analyticsEnabled: nextData.analyticsEnabled,
      marketingEnabled: nextData.marketingEnabled,
      crashReportingEnabled: nextData.crashReportingEnabled,
      version: nextData.version,
    },
    source: nextData.source,
    expiresAt: ttlTimestampFor("consentRecords", now),
  });

  await auditLog({
    action: "consent_updated",
    uid,
    metadata: {
      source: nextData.source,
      analyticsEnabled: nextData.analyticsEnabled,
      marketingEnabled: nextData.marketingEnabled,
      crashReportingEnabled: nextData.crashReportingEnabled,
      version: nextData.version,
    },
  });

  return {
    success: true,
    consent: {
      analyticsEnabled: nextData.analyticsEnabled,
      marketingEnabled: nextData.marketingEnabled,
      crashReportingEnabled: nextData.crashReportingEnabled,
      version: nextData.version,
      updatedAt: nextData.updatedAt,
    },
  };
});

export const getUserConsent = functions.https.onCall(async (_data, context) => {
  const uid = requireAuthAndAppCheck(context);
  const db = admin.firestore();
  const consentDoc = await db.collection("users").doc(uid).collection("privacy").doc("consent").get();
  const consent = consentDoc.exists ? consentDoc.data() : {};

  return {
    success: true,
    consent: {
      analyticsEnabled: consent?.analyticsEnabled ?? false,
      marketingEnabled: consent?.marketingEnabled ?? false,
      crashReportingEnabled: consent?.crashReportingEnabled ?? true,
      version: consent?.version ?? 1,
      updatedAt: consent?.updatedAt ?? null,
    },
  };
});

export const generateDataExport = functions.https.onCall(async (data, context) => {
  const uid = requireAuthAndAppCheck(context);
  const payload = parseOrThrow(ExportRequestSchema, data ?? {}, "Invalid data export request");

  const db = admin.firestore();
  const now = Date.now();
  const exportRef = db.collection("dsar_exports").doc();

  await exportRef.set({
    uid,
    status: "pending",
    format: payload.format,
    requestedAt: now,
    expiresAt: ttlTimestampFor("dsarExports", now),
  });

  const exportPayload = await buildUserExport(db, uid);
  const serialized = payload.format === "csv"
    ? toCsv(exportPayload)
    : JSON.stringify(exportPayload);
  const sizeBytes = Buffer.byteLength(serialized, "utf8");

  await exportRef.set(
    {
      status: "completed",
      completedAt: Date.now(),
      sizeBytes,
      payload: serialized,
      expiresAt: ttlTimestampFor("dsarExports"),
    },
    { merge: true },
  );

  await auditLog({
    action: "dsar_export_generated",
    uid,
    metadata: {
      exportId: exportRef.id,
      format: payload.format,
      sizeBytes,
    },
  });

  return {
    success: true,
    exportId: exportRef.id,
    status: "completed",
    format: payload.format,
    sizeBytes,
  };
});

export const getDataExportStatus = functions.https.onCall(async (data, context) => {
  const uid = requireAuthAndAppCheck(context);
  const payload = parseOrThrow(ExportStatusSchema, data, "Invalid export status request");

  const db = admin.firestore();
  const exportDoc = await db.collection("dsar_exports").doc(payload.exportId).get();
  if (!exportDoc.exists) {
    throw new functions.https.HttpsError("not-found", "Export request not found");
  }

  const exportData = exportDoc.data() as Record<string, unknown>;
  if (exportData.uid !== uid) {
    throw new functions.https.HttpsError("permission-denied", "Export does not belong to authenticated user");
  }

  return {
    success: true,
    export: {
      exportId: exportDoc.id,
      status: exportData.status ?? "pending",
      format: exportData.format ?? "json",
      requestedAt: exportData.requestedAt ?? null,
      completedAt: exportData.completedAt ?? null,
      sizeBytes: exportData.sizeBytes ?? null,
      payload: exportData.payload ?? null,
    },
  };
});

export const registerFcmToken = functions.https.onCall(async (data, context) => {
  const uid = requireAuthAndAppCheck(context);
  const payload = parseOrThrow(RegisterFcmTokenSchema, data, "Invalid FCM registration payload");
  const db = admin.firestore();

  await registerFcmTokenService(db, {
    uid,
    token: payload.token,
    appSurface: payload.appSurface,
    deviceInfo: payload.deviceInfo,
  });

  await auditLog({
    action: "fcm_token_registered",
    uid,
    metadata: {
      appSurface: payload.appSurface,
    },
  });

  return { success: true };
});

export const unregisterFcmToken = functions.https.onCall(async (data, context) => {
  const uid = requireAuthAndAppCheck(context);
  const payload = parseOrThrow(UnregisterFcmTokenSchema, data ?? {}, "Invalid FCM unregister payload");
  const db = admin.firestore();

  const affected = await unregisterFcmTokenService(db, {
    uid,
    token: payload.token,
    reason: payload.reason ?? "logout",
  });

  await auditLog({
    action: "fcm_token_unregistered",
    uid,
    metadata: {
      reason: payload.reason ?? "logout",
      affected,
    },
  });

  return {
    success: true,
    affected,
  };
});

export const acknowledgeDeletionCleanup = functions.https.onCall(async (data, context) => {
  const uid = requireAuthAndAppCheck(context);
  const payload = parseOrThrow(CleanupAckSchema, data, "Invalid cleanup acknowledgement payload");
  const db = admin.firestore();

  const result = await acknowledgeClientCleanup(db, uid, payload.surface as ClientSurface, payload.details);

  await auditLog({
    action: "deletion_cleanup_acknowledged",
    uid,
    metadata: {
      surface: payload.surface,
      status: result.status,
      completed: result.completed,
    },
  });

  return {
    success: true,
    status: result.status,
    completed: result.completed,
  };
});

export const getDeletionStatus = functions.https.onCall(async (_data, context) => {
  const uid = requireAuthAndAppCheck(context);
  const db = admin.firestore();
  const doc = await db.collection("deletion_status").doc(uid).get();

  return {
    success: true,
    status: doc.exists ? doc.data() : null,
  };
});

