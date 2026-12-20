export interface Provenance {
  provider_name: string;
  mode: 'DEMO' | 'DELAYED' | 'LIVE';
  source_url: string | null;
  exchange_or_institution: string | null;
  retrieved_at: string;
  market_timestamp: string | null;
  data_class: 'real_time' | 'delayed' | 'end_of_day';
  delay_seconds: number | null;
  licence: string;
  quality: string;
  validation: string;
  last_successful_update: string | null;
  is_stale: boolean;
  staleness_reason: string | null;
  raw_record_id: string | null;
}

export interface ForecastResponse {
  invalidation_conditions?: string[];
  symbol: string;
  horizon: string;
  horizon_label: string;
  signal: string;
  abstained: boolean;
  abstain_reasons: string[];
  probabilities: { up: number; down: number; neutral: number } | null;
  probability_definition: string;
  expected_return: number | null;
  prediction_interval_90pct: [number, number] | null;
  expected_volatility: number | null;
  downside_risk: number | null;
  scenarios: { bull: number; base: number; bear: number } | null;
  model_confidence: number;
  confidence_score: number | null;
  latest_close: number | null;
  latest_bar_date: string | null;
  opening_outlook: OpeningOutlook | null;
  data_quality_score: number;
  model_version: string;
  created_at: string;
  expires_at: string;
  out_of_sample_performance: Record<string, any>;
  explanation: Record<string, any>;
  provenance: Provenance;
  market_regime?: { regime: string; confidence: number; annualized_realized_volatility: number };
  model_ensemble?: { weights: Record<string, number>; models: string[]; oos_model_diagnostics: Record<string, any> };
  market_context?: { values: Record<string, any>; sources: Record<string, any>; retrieved_at: string };
  disclaimer: string;
}

export interface IndexDTO {
  code: string;
  name: string;
  value: number;
  change: number;
  change_pct: number;
  open: number | null;
  high: number | null;
  low: number | null;
  prev_close: number | null;
  advances: number | null;
  declines: number | null;
  market_ts: string;
  provenance: Provenance;
}

export interface QuoteDTO {
  symbol: string;
  exchange: string;
  name: string;
  last_price: number;
  change: number;
  change_pct: number;
  open: number | null;
  high: number | null;
  low: number | null;
  prev_close: number | null;
  volume: number | null;
  week52_high: number | null;
  week52_low: number | null;
  market_ts: string;
  provenance: Provenance;
}

export interface Meta {
  product_name: string;
  version: string;
  environment: string;
  data_mode: 'DEMO' | 'DELAYED' | 'LIVE';
  is_demo: boolean;
  currency: string;
  timezone: string;
  disclaimers: Record<string, string>;
  feature_flags: Record<string, boolean>;
  providers: Record<string, { provider: string; mode: string; healthy: boolean }>;
  indices: { code: string; name: string }[];
}

export interface Bar {
  bar_date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  adj_close: number;
  volume: number;
}

export interface NewsItem {
  id: number;
  headline: string;
  neutral_summary: string;
  publisher: string;
  publisher_tier: number;
  author: string | null;
  url: string;
  published_at: string;
  event_category: string;
  symbols: string[];
  confidence: number;
  materiality: number;
  sentiment: number;
  verification_status: string;
  provenance: Provenance;
}

export interface OpeningOutlook {
  direction: 'positive' | 'negative' | 'flat' | 'abstain';
  probabilities: { positive: number; negative: number; flat: number } | null;
  confidence_score: number | null;
  confidence_probability_pct: number | null;
  abstained: boolean;
  abstain_reasons?: string[];
  out_of_sample_performance: {
    directional_accuracy: number;
    log_loss: number;
    brier: number;
    ece_up: number;
  };
  label: string;
}

export interface DailyReportItem {
  symbol: string;
  name: string;
  asset_class: 'equity' | 'index' | 'metal';
  sector: string;
  price: number | null;
  price_unit: string;
  latest_bar_date: string | null;
  opening_outlook: OpeningOutlook | null;
  abstained: boolean;
  abstain_reasons: string[];
  provenance: Provenance | null;
}

export interface DailyMarketReport {
  report_date: string;
    forecast_for?: string;
  generated_at: string;
  data_mode: string;
  coverage: {
    supported_assets: number;
    covered_equities: number;
    covered_indices: number;
    covered_metals: number;
    usable_opening_outlooks: number;
    abstained: number;
    universe_note: string;
  };
  breadth: { positive: number; negative: number; abstained_or_flat: number };
  items: DailyReportItem[];
  disclaimer: string;
}

export interface LearningCalibrationBin {
  confidence_bucket: string;
  average_confidence: number;
  empirical_accuracy: number;
  samples: number;
}

export interface LearningOutcome {
  forecast_id: number;
  symbol: string | null;
  horizon: string;
  predicted_signal: string;
  predicted_confidence: number;
  actual_direction: string;
  realized_return: number;
  correct: boolean | null;
  evaluated_at: string;
}

export interface ForecastLearningStatus {
  symbol: string;
  horizon: string;
  total_predictions: number;
  scored_predictions: number;
  pending_predictions: number;
  interval_coverage?: number | null;
  interval_observations?: number;
  correct_predictions: number;
  accuracy: number | null;
  accuracy_percent: number | null;
  brier_score: number | null;
  calibration_bins: LearningCalibrationBin[];
  recent_outcomes: LearningOutcome[];
  learning_method: string;
  minimum_samples_for_blend: number;
  learning_status: 'warming_up' | 'learning';
}

export interface ForecastOutcomeEvaluation {
  evaluated: number;
  skipped: number;
  pending: number;
  evaluated_at: string;
}

export interface LocalAiStatus {
  available: boolean;
  model_available?: boolean;
  model: string;
  provider: string;
  models?: string[];
  base_url?: string;
  error?: string;
  text?: string;
}
