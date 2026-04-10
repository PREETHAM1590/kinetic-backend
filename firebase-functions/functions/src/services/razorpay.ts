import * as crypto from "crypto";
import axios from "axios";
import { RazorpayOrder } from "../types";

function getRazorpayCredentials() {
  const keyId = process.env.RAZORPAY_KEY_ID;
  const keySecret = process.env.RAZORPAY_KEY_SECRET;
  if (!keyId || !keySecret) throw new Error("RAZORPAY credentials not configured");
  return { keyId, keySecret };
}

export async function createOrder(
  amountInPaise: number,
  receiptId: string,
  notes: Record<string, string>
): Promise<RazorpayOrder> {
  const { keyId, keySecret } = getRazorpayCredentials();
  
  const response = await axios.post(
    "https://api.razorpay.com/v1/orders",
    {
      amount: amountInPaise,
      currency: "INR",
      receipt: receiptId,
      notes,
    },
    {
      auth: { username: keyId, password: keySecret },
      headers: { "Content-Type": "application/json" },
    }
  );
  
  return response.data as RazorpayOrder;
}

export async function verifyPaymentSignature(
  orderId: string,
  paymentId: string,
  signature: string
): Promise<boolean> {
  const { keySecret } = getRazorpayCredentials();
  const body = `${orderId}|${paymentId}`;
  const expectedSignature = crypto
    .createHmac("sha256", keySecret)
    .update(body)
    .digest("hex");
  return crypto.timingSafeEqual(
    Buffer.from(expectedSignature, "hex"),
    Buffer.from(signature, "hex")
  );
}

export function verifyWebhookSignature(
  rawBody: string,
  signature: string
): boolean {
  const webhookSecret = process.env.RAZORPAY_WEBHOOK_SECRET;
  if (!webhookSecret) throw new Error("RAZORPAY_WEBHOOK_SECRET not configured");
  const expectedSignature = crypto
    .createHmac("sha256", webhookSecret)
    .update(rawBody)
    .digest("hex");
  try {
    return crypto.timingSafeEqual(
      Buffer.from(expectedSignature, "hex"),
      Buffer.from(signature, "hex")
    );
  } catch {
    return false; // timingSafeEqual throws if lengths differ
  }
}
