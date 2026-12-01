export type Language = 'en' | 'kn' | 'hi';

export type SourceBadgeType = 'LIVE' | 'MANUAL' | 'SAMPLE' | 'ESTIMATE' | 'SIMULATED';

export interface UserProfile {
  uid: string;
  phone?: string | null;
  email?: string | null;
  name: string;
  village: string;
  district: string;
  language: Language;
  role: 'farmer' | 'admin';
  default_market_id: string;
  moisture_sensor_type: 'unconfigured' | 'soil_preharvest' | 'crate_surface_humidity' | 'none';
  moisture_prompt_answered: boolean;
  onboarding_complete: boolean;
  transport_rate_override_inr_km?: number | null;
  simulator_enabled?: boolean;
}

export interface MarketNetReturn {
  market_id: string;
  market_name: string;
  district: string;
  distance_km: number;
  grade: string;
  weight_kg: number;
  shared_crates_in_trip: number;
  gross_price_per_kg: number;
  gross_total_inr: number;
  quality_discount_pct: number;
  quality_discount_per_kg: number;
  quality_discount_total_inr: number;
  transport_per_kg: number;
  transport_total_inr: number;
  commission_pct: number;
  commission_per_kg: number;
  commission_total_inr: number;
  net_return_per_kg: number;
  net_return_total_inr: number;
  price_source: SourceBadgeType;
  calculation_source: SourceBadgeType;
  waterfall: Array<{ step: string; per_kg: number; total_inr: number }>;
}

export interface CrateBoardItem {
  crate_id: string;
  rec_id: string;
  label: string;
  variety: string;
  ripeness_stage: string;
  harvest_date: string;
  device_id?: string | null;
  farmer_damage_pct: number;
  qr_payload?: string;
  shelf_life_min_days: number;
  shelf_life_max_days: number;
  shelf_life_label: string;
  shelf_life_source: SourceBadgeType;
  risk: 'Low' | 'Medium' | 'High';
  confidence: 'Low' | 'Medium' | 'High';
  category: 'SELL_FIRST' | 'SELL_SOON' | 'HOLD';
  estimated_grade: 'A' | 'B' | 'C';
  weight_kg: number;
  weight_source: SourceBadgeType;
  weight_loss_pct: number;
  latest_temperature_c?: number | null;
  latest_humidity_pct?: number | null;
  telemetry_source: SourceBadgeType;
  last_updated?: string;
  factors: string[];
  why_summary: string;
  rule_source: string;
  best_market?: MarketNetReturn;
  rescue_recommended: boolean;
}

export interface StorageAction {
  action_id: string;
  crate_id: string;
  rule_key: string;
  priority: number;
  title: string;
  instructions: string;
  status: 'pending' | 'done_verifying' | 'worked' | 'not_yet';
  baseline_temp?: number | null;
  baseline_humidity?: number | null;
  verified_temp?: number | null;
  verified_humidity?: number | null;
  verification_message?: string | null;
}

export interface RescueBuyer {
  buyer_id: string;
  name: string;
  category: string;
  category_label: string;
  district: string;
  distance_km: number;
  travel_time_mins: number;
  accepted_qualities: string[];
  quality_match: boolean;
  price_band_min_inr: number;
  price_band_max_inr: number;
  estimated_transport_inr: number;
  estimated_net_total_inr: number;
  urgency_score: number;
  phone: string;
  call_link: string;
  whatsapp_link: string;
  notes: string;
  source: SourceBadgeType;
}
