import { CircleCheck, CircleAlert, OctagonAlert, TriangleAlert, type LucideIcon } from "lucide-react";

/** Risk bands as returned by the API (`terratrix_scoring.types.RiskBand`). */
export const RISK_BANDS = ["LOW", "MODERATE", "HIGH", "EXTREME"] as const;
export type RiskBand = (typeof RISK_BANDS)[number];

type BandStyle = {
  label: string;
  icon: LucideIcon;
  /** Tinted chip: background + AA-contrast text. */
  chip: string;
  /** Solid fill for bars, legend swatches and map cells. */
  fill: string;
};

// Bands are always shown as text + colour + icon, never colour alone (WCAG, ARCHITECTURE §14.5).
export const BAND_STYLES: Record<RiskBand, BandStyle> = {
  LOW: { label: "Low", icon: CircleCheck, chip: "bg-risk-low-bg text-risk-low-fg", fill: "bg-risk-low" },
  MODERATE: {
    label: "Moderate",
    icon: CircleAlert,
    chip: "bg-risk-moderate-bg text-risk-moderate-fg",
    fill: "bg-risk-moderate",
  },
  HIGH: { label: "High", icon: TriangleAlert, chip: "bg-risk-high-bg text-risk-high-fg", fill: "bg-risk-high" },
  EXTREME: {
    label: "Extreme",
    icon: OctagonAlert,
    chip: "bg-risk-extreme-bg text-risk-extreme-fg",
    fill: "bg-risk-extreme",
  },
};
