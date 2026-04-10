export const MembershipTier = {
  BASIC: 'basic',
  STANDARD: 'standard',
  ELITE: 'elite',
  PREMIUM: 'premium',
} as const;
export type MembershipTierValue = typeof MembershipTier[keyof typeof MembershipTier];

export const BookingStatus = {
  PENDING: 'pending',
  APPROVED: 'approved',
  REJECTED: 'rejected',
  CANCELLED: 'cancelled',
  COMPLETED: 'completed',
} as const;

export type BookingStatusValue = typeof BookingStatus[keyof typeof BookingStatus];

export interface RegionHint {
  state: string;
  district: string;
}

export interface NutritionData {
  dish: string;
  district: string;
  state: string;
  calories: number;
  protein_g: number;
  carbs_g: number;
  fat_g: number;
  fiber_g: number;
  portion_size_g: number;
  region_note: string;
  last_updated: number;
  source: 'IFCT' | 'GEMINI' | 'CROWD';
}

export interface BookingRequest {
  gymId: string;
  userId: string;
  serviceId: string;
  slotTime: number; // Unix timestamp ms
  bookingType: 'INSTANT' | 'APPROVAL' | 'PREPAID';
}

export interface MembershipRequest {
  gymId: string;
  userId: string;
  action: 'PAUSE' | 'RESUME' | 'RENEW' | 'UPGRADE';
  targetTier?: string;
  pauseUntilMs?: number;
}

export interface ChatMessageRequest {
  fromUserId: string;
  toUserId: string;
  gymId: string;
  ciphertextBase64: string;
  timestamp: number;
}

export interface RazorpayOrder {
  id: string;
  amount: number;
  currency: string;
  receipt: string;
  status: string;
}

export interface ServiceDoc {
  name: string;
  category: string;
  bookingType: 'INSTANT' | 'APPROVAL' | 'PREPAID';
  includedInTiers: string[];
  payPerUsePrice: number;
  isActive: boolean;
}

export interface MemberDoc {
  membershipTier: string;
  trainerId: string;
  joinDate: number;
  pausedUntilMs?: number;
}
