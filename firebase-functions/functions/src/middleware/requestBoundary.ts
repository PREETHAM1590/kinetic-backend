import * as admin from "firebase-admin";
import * as functions from "firebase-functions";
import { z } from "zod";
import { isDeletionActive } from "../services/deletionGuard";

type PayloadSource = "body" | "query";

interface BoundaryDenyDetails {
  details?: unknown;
  authUid?: string | null;
  gymId?: string | null;
  conversationId?: string | null;
}

interface BoundaryError {
  status: number;
  code:
    | "METHOD_NOT_ALLOWED"
    | "MISSING_AUTH_TOKEN"
    | "INVALID_AUTH_TOKEN"
    | "MISSING_APP_CHECK_TOKEN"
    | "INVALID_APP_CHECK_TOKEN"
    | "INVALID_REQUEST"
    | "AUTH_UID_MISMATCH"
    | "DELETION_IN_PROGRESS";
  message: string;
  details?: unknown;
}

export interface RequestBoundaryContext<TPayload> {
  requestId: string | null;
  route: string;
  db: admin.firestore.Firestore;
  decodedToken: admin.auth.DecodedIdToken;
  authUid: string;
  payload: TPayload;
  telemetry: {
    route: string;
    requestId: string | null;
    uid: string;
    gymId: string | null;
    conversationId: string | null;
  };
}

export interface RequestBoundaryOptions<TPayload> {
  route: string;
  method?: "GET" | "POST";
  payloadSource?: PayloadSource;
  schema: z.ZodType<TPayload>;
  requireAppCheck?: boolean;
  invalidRequestMessage?: string;
  resolveActorUid?: (payload: TPayload) => string | null;
  actorUidField?: string;
  resolveDeletionUids?: (payload: TPayload) => string[];
  deletionErrorMessage?: string;
  buildTelemetry?: (payload: TPayload) => {
    gymId?: string | null;
    conversationId?: string | null;
  };
}

function sendBoundaryError(
  res: functions.Response<unknown>,
  route: string,
  requestId: string | null,
  error: BoundaryError,
  denyDetails: BoundaryDenyDetails = {},
): null {
  functions.logger.info("request_boundary_denied", {
    route,
    requestId,
    code: error.code,
    reason: error.message,
    uid: denyDetails.authUid ?? null,
    gymId: denyDetails.gymId ?? null,
    conversationId: denyDetails.conversationId ?? null,
    details: denyDetails.details ?? error.details ?? null,
  });

  const body: Record<string, unknown> = {
    error: error.message,
    code: error.code,
  };
  if (error.details !== undefined) {
    body.details = error.details;
  }

  res.status(error.status).json(body);
  return null;
}

function readAppCheckToken(req: functions.https.Request): string | null {
  const headerViaGet = req.get?.("x-firebase-appcheck");
  if (typeof headerViaGet === "string" && headerViaGet.length > 0) {
    return headerViaGet;
  }

  const headerViaMap = req.headers["x-firebase-appcheck"];
  if (typeof headerViaMap === "string" && headerViaMap.length > 0) {
    return headerViaMap;
  }

  return null;
}

function readPayload<TPayload>(
  req: functions.https.Request,
  schema: z.ZodType<TPayload>,
  payloadSource: PayloadSource,
): z.SafeParseReturnType<TPayload, TPayload> {
  if (payloadSource === "query") {
    return schema.safeParse(req.query);
  }
  return schema.safeParse(req.body);
}

export async function withRequestBoundary<TPayload>(
  req: functions.https.Request,
  res: functions.Response<unknown>,
  options: RequestBoundaryOptions<TPayload>,
): Promise<RequestBoundaryContext<TPayload> | null> {
  const method = options.method ?? "POST";
  const payloadSource = options.payloadSource ?? "body";
  const requestId = (typeof req.get === "function" ? req.get("x-request-id") : null) ?? null;

  if (req.method !== method) {
    return sendBoundaryError(res, options.route, requestId, {
      status: 405,
      code: "METHOD_NOT_ALLOWED",
      message: "Method not allowed",
    });
  }

  const authHeader = req.headers.authorization;
  if (!authHeader?.startsWith("Bearer ")) {
    return sendBoundaryError(res, options.route, requestId, {
      status: 401,
      code: "MISSING_AUTH_TOKEN",
      message: "Missing authorization token",
    });
  }

  let decodedToken: admin.auth.DecodedIdToken;
  try {
    decodedToken = await admin.auth().verifyIdToken(authHeader.split("Bearer ")[1]);
  } catch {
    return sendBoundaryError(res, options.route, requestId, {
      status: 401,
      code: "INVALID_AUTH_TOKEN",
      message: "Invalid or expired token",
    });
  }

  if (options.requireAppCheck ?? true) {
    const appCheckToken = readAppCheckToken(req);
    if (!appCheckToken) {
      return sendBoundaryError(
        res,
        options.route,
        requestId,
        {
          status: 401,
          code: "MISSING_APP_CHECK_TOKEN",
          message: "Missing App Check token",
        },
        { authUid: decodedToken.uid },
      );
    }

    try {
      await admin.appCheck().verifyToken(appCheckToken);
    } catch {
      return sendBoundaryError(
        res,
        options.route,
        requestId,
        {
          status: 401,
          code: "INVALID_APP_CHECK_TOKEN",
          message: "Invalid App Check token",
        },
        { authUid: decodedToken.uid },
      );
    }
  }

  const parsed = readPayload(req, options.schema, payloadSource);
  if (!parsed.success) {
    return sendBoundaryError(
      res,
      options.route,
      requestId,
      {
        status: 400,
        code: "INVALID_REQUEST",
        message: options.invalidRequestMessage ?? "Invalid request",
        details: parsed.error.issues,
      },
      { authUid: decodedToken.uid, details: parsed.error.issues },
    );
  }

  const payload = parsed.data;
  const telemetry = options.buildTelemetry?.(payload) ?? {};

  if (options.resolveActorUid) {
    const actorUid = options.resolveActorUid(payload);
    if (actorUid && actorUid !== decodedToken.uid) {
      const mismatchField = options.actorUidField ?? "userId";
      return sendBoundaryError(
        res,
        options.route,
        requestId,
        {
          status: 403,
          code: "AUTH_UID_MISMATCH",
          message: `Token does not match ${mismatchField}`,
        },
        {
          authUid: decodedToken.uid,
          gymId: telemetry.gymId ?? null,
          conversationId: telemetry.conversationId ?? null,
          details: {
            actorUid,
            authUid: decodedToken.uid,
          },
        },
      );
    }
  }

  if (options.resolveDeletionUids) {
    const deletionUids = Array.from(new Set(options.resolveDeletionUids(payload).filter(Boolean)));
    if (deletionUids.length > 0) {
      const db = admin.firestore();
      const deletionStates = await Promise.all(deletionUids.map((uid) => isDeletionActive(db, uid)));
      if (deletionStates.some(Boolean)) {
        return sendBoundaryError(
          res,
          options.route,
          requestId,
          {
            status: 409,
            code: "DELETION_IN_PROGRESS",
            message: options.deletionErrorMessage ?? "Account deletion is in progress",
          },
          {
            authUid: decodedToken.uid,
            gymId: telemetry.gymId ?? null,
            conversationId: telemetry.conversationId ?? null,
            details: {
              uids: deletionUids,
              states: deletionStates,
            },
          },
        );
      }
    }
  }

  return {
    requestId,
    route: options.route,
    db: admin.firestore(),
    decodedToken,
    authUid: decodedToken.uid,
    payload,
    telemetry: {
      route: options.route,
      requestId,
      uid: decodedToken.uid,
      gymId: telemetry.gymId ?? null,
      conversationId: telemetry.conversationId ?? null,
    },
  };
}