import type { RiskBand } from "@/lib/risk";

/** One hazard in a report's breakdown. `score` is null when the data version lacks that hazard. */
export type HazardBlock = {
  score: number | null;
  level: RiskBand | null;
  available?: boolean;
  note?: string;
  resolution_m?: number;
  resolution_km?: number;
  /** Flood only: `point_30m` is the exact location, `cell_average` the surrounding area. */
  basis?: "point_30m" | "cell_average";
  evidence?: Record<string, string | number | boolean | null>;
  reasons?: { code: string; text: string }[];
};

export type Recommendation = { code: string; label: string; policy_version: string; disclaimer: string };

/** `GET /api/v1/risk-report/{id}` and the `data` of `POST /api/v1/risk-report`. */
export type RiskReport = {
  report_id: string;
  client_reference: string | null;
  created_at: string;
  livemode: boolean;
  location: {
    latitude: number;
    longitude: number;
    h3_cell: string;
    state: string;
    lga: string;
    agro_ecological_zone: string;
    country: string;
  };
  crop: {
    type: string;
    planting_bucket: string;
    season_window: { start: string; end: string };
    sensitive_stage: { name: string; start: string; end: string };
  };
  risk_summary: {
    composite_score: number | null;
    risk_level: RiskBand | null;
    dominant_hazard: "flood" | "drought" | "heat" | null;
    confidence: { score: number; level: "LOW" | "MEDIUM" | "HIGH" } | null;
  };
  breakdown: { flood_risk: HazardBlock; drought_risk: HazardBlock; heat_stress: HazardBlock };
  recommendation: Recommendation | null;
  notices: { code: string; text: string }[];
  metadata: {
    model_version: string;
    data_version: string;
    historical_years: number;
    data_sources: string[];
    processing_ms?: number;
  };
};

/** One row of `GET /api/v1/risk-reports`. */
export type ReportListItem = {
  report_id: string;
  client_reference: string | null;
  created_at: string;
  crop_type: string;
  planting_bucket: string;
  h3_cell: string;
  state: string;
  lga: string;
  composite_score: number | null;
  risk_level: RiskBand | null;
  drought_score: number | null;
  flood_score: number | null;
  heat_score: number | null;
  dominant_hazard: "flood" | "drought" | "heat" | null;
  confidence_level: "LOW" | "MEDIUM" | "HIGH" | null;
};
