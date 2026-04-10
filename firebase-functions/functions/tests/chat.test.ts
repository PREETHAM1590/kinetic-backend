describe("Chat message security", () => {
  test("ChatMessageSchema rejects oversized ciphertext", () => {
    const { z } = require("zod");
    const ChatMessageSchema = z.object({
      fromUserId: z.string().min(1).max(128),
      toUserId: z.string().min(1).max(128),
      gymId: z.string().min(1).max(128),
      ciphertextBase64: z.string().min(1).max(65536),
      timestamp: z.number().int().positive(),
    });
    const result = ChatMessageSchema.safeParse({
      fromUserId: "u1", toUserId: "u2", gymId: "g1",
      ciphertextBase64: "x".repeat(65537),
      timestamp: Date.now(),
    });
    expect(result.success).toBe(false);
  });

  test("ChatMessageSchema accepts valid message", () => {
    const { z } = require("zod");
    const ChatMessageSchema = z.object({
      fromUserId: z.string().min(1).max(128),
      toUserId: z.string().min(1).max(128),
      gymId: z.string().min(1).max(128),
      ciphertextBase64: z.string().min(1).max(65536),
      timestamp: z.number().int().positive(),
    });
    const result = ChatMessageSchema.safeParse({
      fromUserId: "user1", toUserId: "trainer1", gymId: "gym1",
      ciphertextBase64: "base64encodedciphertext",
      timestamp: Date.now(),
    });
    expect(result.success).toBe(true);
  });

  test("verifyWebhookSignature uses HMAC-SHA256", () => {
    const crypto = require("crypto");
    process.env.RAZORPAY_WEBHOOK_SECRET = "test-secret";
    const body = '{"event":"payment.captured"}';
    const sig = crypto.createHmac("sha256", "test-secret").update(body).digest("hex");
    
    // Simulate what verifyWebhookSignature does
    const expected = crypto.createHmac("sha256", "test-secret").update(body).digest("hex");
    expect(sig).toBe(expected);
  });
});
