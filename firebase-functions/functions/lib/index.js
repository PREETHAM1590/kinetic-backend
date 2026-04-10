"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || (function () {
    var ownKeys = function(o) {
        ownKeys = Object.getOwnPropertyNames || function (o) {
            var ar = [];
            for (var k in o) if (Object.prototype.hasOwnProperty.call(o, k)) ar[ar.length] = k;
            return ar;
        };
        return ownKeys(o);
    };
    return function (mod) {
        if (mod && mod.__esModule) return mod;
        var result = {};
        if (mod != null) for (var k = ownKeys(mod), i = 0; i < k.length; i++) if (k[i] !== "default") __createBinding(result, mod, k[i]);
        __setModuleDefault(result, mod);
        return result;
    };
})();
Object.defineProperty(exports, "__esModule", { value: true });
exports.deleteUserData = exports.razorpayWebhook = exports.storeChatMessage = exports.manageMembership = exports.createBooking = exports.getNutrition = void 0;
const admin = __importStar(require("firebase-admin"));
// Initialize Firebase Admin (only once)
if (!admin.apps.length) {
    admin.initializeApp();
}
var nutrition_1 = require("./nutrition");
Object.defineProperty(exports, "getNutrition", { enumerable: true, get: function () { return nutrition_1.getNutrition; } });
var booking_1 = require("./booking");
Object.defineProperty(exports, "createBooking", { enumerable: true, get: function () { return booking_1.createBooking; } });
var membership_1 = require("./membership");
Object.defineProperty(exports, "manageMembership", { enumerable: true, get: function () { return membership_1.manageMembership; } });
var chat_1 = require("./chat");
Object.defineProperty(exports, "storeChatMessage", { enumerable: true, get: function () { return chat_1.storeChatMessage; } });
var razorpayWebhook_1 = require("./razorpayWebhook");
Object.defineProperty(exports, "razorpayWebhook", { enumerable: true, get: function () { return razorpayWebhook_1.razorpayWebhook; } });
var deleteUserData_1 = require("./deleteUserData");
Object.defineProperty(exports, "deleteUserData", { enumerable: true, get: function () { return deleteUserData_1.deleteUserData; } });
//# sourceMappingURL=index.js.map