import * as admin from "firebase-admin";

export interface AuditEvent {
  action: string;
  uid?: string;
  gymId?: string;
  resourceId?: string;
  resourceType?: string;
  metadata?: Record<string, unknown>;
}

export async function auditLog(event: AuditEvent): Promise<void> {
  const db = admin.firestore();
  await db.collection("audit_logs").add({
    ...event,
    timestamp: Date.now(),
    timestampIso: new Date().toISOString(),
  });
}
