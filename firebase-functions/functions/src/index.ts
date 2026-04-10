import * as admin from "firebase-admin";

// Initialize Firebase Admin (only once)
if (!admin.apps.length) {
  admin.initializeApp();
}

export { getNutrition } from "./nutrition";
export { createBooking } from "./booking";
export { manageMembership } from "./membership";
export { storeChatMessage } from "./chat";
export { razorpayWebhook } from "./razorpayWebhook";
export { deleteUserData } from "./deleteUserData";
