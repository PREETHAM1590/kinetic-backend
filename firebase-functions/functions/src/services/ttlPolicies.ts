import * as admin from "firebase-admin";

const DAY_MS = 24 * 60 * 60 * 1000;

const RETENTION_DAYS = {
  workoutHistory: 90,
  chatMessages: 90,
  bookingHistory: 90,
  scanImages: 30,
  nutritionCache: 7,
  sessionLogs: 90,
  auditLogs: 90,
  consentRecords: 365 * 3,
  dsarExports: 7,
  deletionStatus: 90,
} as const;

export type TtlCollection = keyof typeof RETENTION_DAYS;

function assertSupportedCollection(collection: string): asserts collection is TtlCollection {
  if (!(collection in RETENTION_DAYS)) {
    throw new Error(`Unsupported TTL collection: ${collection}`);
  }
}

export function retentionDaysFor(collection: TtlCollection): number {
  return RETENTION_DAYS[collection];
}

export function ttlTimestampFor(
  collection: TtlCollection,
  fromMillis: number = Date.now(),
): admin.firestore.Timestamp {
  const ttlMs = retentionDaysFor(collection) * DAY_MS;
  return admin.firestore.Timestamp.fromMillis(fromMillis + ttlMs);
}

export function ttlTimestampForUnsafe(
  collection: string,
  fromMillis: number = Date.now(),
): admin.firestore.Timestamp {
  assertSupportedCollection(collection);
  return ttlTimestampFor(collection, fromMillis);
}
