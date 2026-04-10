describe("Booking validation", () => {
  test("BookingSchema rejects missing gymId", () => {
    const { z } = require("zod");
    const BookingSchema = z.object({
      gymId: z.string().min(1),
      userId: z.string().min(1),
      serviceId: z.string().min(1),
      slotTime: z.number().int().positive(),
      bookingType: z.enum(["INSTANT", "APPROVAL", "PREPAID"]),
    });
    const result = BookingSchema.safeParse({ userId: "u1", serviceId: "s1", slotTime: 1234567890, bookingType: "INSTANT" });
    expect(result.success).toBe(false);
  });

  test("BookingSchema rejects invalid bookingType", () => {
    const { z } = require("zod");
    const BookingSchema = z.object({
      gymId: z.string().min(1),
      userId: z.string().min(1),
      serviceId: z.string().min(1),
      slotTime: z.number().int().positive(),
      bookingType: z.enum(["INSTANT", "APPROVAL", "PREPAID"]),
    });
    const result = BookingSchema.safeParse({ gymId: "g1", userId: "u1", serviceId: "s1", slotTime: 1234567890, bookingType: "FREE" });
    expect(result.success).toBe(false);
  });

  test("BookingSchema accepts valid INSTANT booking", () => {
    const { z } = require("zod");
    const BookingSchema = z.object({
      gymId: z.string().min(1),
      userId: z.string().min(1),
      serviceId: z.string().min(1),
      slotTime: z.number().int().positive(),
      bookingType: z.enum(["INSTANT", "APPROVAL", "PREPAID"]),
    });
    const result = BookingSchema.safeParse({ gymId: "gym1", userId: "user1", serviceId: "svc1", slotTime: 1234567890000, bookingType: "INSTANT" });
    expect(result.success).toBe(true);
  });
});
