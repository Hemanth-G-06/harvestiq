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
  role: 'farmer' | 'buyer' | 'admin';
  default_market_id: string;
  moisture_sensor_type: 'unconfigured' | 'soil_preharvest' | 'crate_surface_humidity' | 'none';
  moisture_prompt_answered: boolean;
  onboarding_complete: boolean;
  transport_rate_override_inr_km?: number | null;
}

export interface BatchRecord {
  batch_id: string;
  uid: string;
  batch_name: string;
  variety: string;
  harvest_date: string;
  quantity_crates: number;
  initial_weight_kg: number;
  remaining_weight_kg: number;
  sold_weight_kg: number;
  spoiled_weight_kg: number;
  location: string;
  ripeness_stage: string;
  grade: 'A' | 'B' | 'C';
  grade_source: SourceBadgeType | string;
  defect_pct: number;
  cv_confidence?: number | null;
  cv_summary?: string | null;
  storage_type: string;
  status: 'active' | 'partial' | 'sold' | 'archived';
  notes?: string | null;
  is_sample: boolean;
  created_at: string;
  updated_at: string;
  qr?: { qr_id: string; payload_url: string; svg_data?: string } | null;
  latest_image?: any;
}

export interface FreshGuardAssessment {
  assessment_id: string;
  batch_id: string;
  batch_name: string;
  risk_level: 'Low' | 'Medium' | 'High';
  days_left_min: number;
  days_left_max: number;
  days_left_range_label: string;
  days_left_source: SourceBadgeType;
  confidence: 'Low' | 'Medium' | 'High';
  weighted_temp_c?: number | null;
  weighted_humidity_pct?: number | null;
  latest_temp_c?: number | null;
  latest_humidity_pct?: number | null;
  latest_hx711_weight_kg?: number | null;
  weight_loss_pct: number;
  latest_moisture_pct?: number | null;
  moisture_label: string;
  moisture_used_in_freshness: boolean;
  moisture_note?: string | null;
  telemetry_source: SourceBadgeType | string;
  connection_status: string;
  status_message: string;
  last_received_at?: string | null;
  linked_device?: any;
  factors: string[];
  storage_actions: Array<{ action: string; reason: string }>;
  alerts_triggered: any[];
  rule_source: string;
  assessed_at: string;
}

export interface MarketNetReturn {
  market_id?: string;
  market_name?: string;
  target_type: string;
  target_id: string;
  name: string;
  district: string;
  distance_km: number;
  capacity_kg: number;
  grade: string;
  quantity_kg: number;
  selling_price_per_kg: number;
  gross_total_inr: number;
  transport_cost_inr: number;
  transport_per_kg: number;
  commission_pct: number;
  commission_inr: number;
  commission_per_kg: number;
  quality_discount_pct: number;
  quality_discount_inr: number;
  quality_discount_per_kg: number;
  net_return_total_inr: number;
  net_return_per_kg: number;
  price_source: SourceBadgeType;
  calculation_source: SourceBadgeType;
  breakdown: Array<{ step: string; per_kg: number; total_inr: number }>;
  waterfall?: Array<{ step: string; per_kg: number; total_inr: number }>;
}

export interface OptimizerRecommendation {
  rec_id: string;
  batch_id: string;
  batch_name: string;
  variety: string;
  grade: string;
  remaining_weight_kg: number;
  category: 'SELL FIRST' | 'SELL SOON' | 'HOLD';
  when_to_sell: string;
  risk_level: 'Low' | 'Medium' | 'High';
  days_left_range_label: string;
  confidence: 'Low' | 'Medium' | 'High';
  urgency_score: number;
  net_return_score: number;
  total_score: number;
  best_market_or_buyer: string;
  best_target_type: string;
  best_target_id: string;
  expected_net_inr: number;
  expected_net_per_kg: number;
  baseline_nearest_inr: number;
  extra_vs_baseline_inr: number;
  split_plan: any[];
  why: string[];
  calculation: {
    inputs: Record<string, any>;
    formula_steps: string[];
  };
  source: SourceBadgeType;
  price_source: SourceBadgeType;
  created_at: string;
}
