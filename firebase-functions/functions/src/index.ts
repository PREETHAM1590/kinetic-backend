import * as admin from "firebase-admin";

if (!admin.apps.length) {
  admin.initializeApp();
}

export { getNutrition } from "./nutrition";
export { createBooking } from "./booking";
export { manageMembership } from "./membership";
export { storeChatMessage, bootstrapConversationKey } from "./chat";
export { razorpayWebhook } from "./razorpayWebhook";
export { deleteUserData } from "./deleteUserData";

export {
  updateUserConsent,
  getUserConsent,
  generateDataExport,
  getDataExportStatus,
  registerFcmToken,
  unregisterFcmToken,
  acknowledgeDeletionCleanup,
  getDeletionStatus,
} from "./privacy";
