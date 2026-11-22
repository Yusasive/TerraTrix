import { RiskBandBadge } from "@/components/ui/risk-band";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { basisText, ScoreBar } from "@/components/reports/hazard-rows";
import type { HazardBlock, RiskReport } from "@/lib/api/types";
import { HAZARD_LABELS } from "@/lib/format";

type Fact = { label: string; text: string; meter?: number };

const yesNo = (v: unknown, yes: string, no: string) => (v ? yes : no);
const num = (v: unknown, digits = 1) => (typeof v === "number" ? v.toLocaleString("en-NG", { maximumFractionDigits: digits }) : String(v));

/** Human labels and units for the evidence keys the API returns. Unknown keys are shown plainly. */
const FACTS: Record<string, (v: string | number | boolean | null) => Fact | null> = {
  elevation_m: (v) => ({ label: "Elevation", text: `${num(v, 0)} m` }),
  height_above_nearest_drainage_m: (v) => ({ label: "Height above the nearest drainage channel", text: `${num(v)} m` }),
  distance_to_major_river_km: (v) => ({ label: "Distance to a major river", text: `${num(v)} km` }),
  surface_water_occurrence_pct: (v) => ({ label: "Surface water within 500 m", text: `${num(v, 0)}% of the time`, meter: Number(v) }),
  max_5day_rainfall_mm: (v) => ({ label: "Heaviest 5-day rainfall (average)", text: `${num(v, 0)} mm` }),
  satellite_flood_history_included: (v) => ({ label: "Satellite flood history", text: yesNo(v, "Included", "Not yet included") }),
  seasonal_rainfall_mean_mm: (v) => ({ label: "Rainfall in the season (average)", text: `${num(v, 0)} mm` }),
  drought_season_frequency: (v) => ({ label: "Seasons with drought", text: `${num(Number(v) * 100, 0)}%`, meter: Number(v) * 100 }),
  dry_spells_per_season: (v) => ({ label: "Dry spells of 7+ days per season", text: num(v) }),
  max_consecutive_dry_days_mean: (v) => ({ label: "Longest dry run (average)", text: `${num(v, 0)} days` }),
  onset_variability_days: (v) => ({ label: "Rain start varies by", text: `${num(v, 0)} days` }),
  rainfall_trend_mm_per_decade: (v) => ({ label: "Rainfall trend", text: `${num(v)} mm per decade` }),
  rainfall_trend_significant: (v) => ({ label: "Rainfall trend is statistically clear", text: yesNo(v, "Yes", "No") }),
  heat_limit_c: (v) => ({ label: "Damaging heat above", text: `${num(v, 0)} °C` }),
  sensitive_stage: (v) => ({ label: "Sensitive stage", text: String(v) }),
  heat_days_per_season_mean: (v) => ({ label: "Heat days in the sensitive stage (average)", text: num(v) }),
  hot_season_frequency: (v) => ({ label: "Seasons with damaging heat", text: `${num(Number(v) * 100, 0)}%`, meter: Number(v) * 100 }),
  heat_days_trend_per_decade: (v) => ({ label: "Heat-day trend", text: `${num(v)} days per decade` }),
  heat_days_trend_significant: (v) => ({ label: "Heat trend is statistically clear", text: yesNo(v, "Yes", "No") }),
  from_neighbouring_pixel: (v) => (v ? { label: "Coastal location", text: "Uses the nearest land temperature cell" } : null),
};

function facts(block: HazardBlock): Fact[] {
  return Object.entries(block.evidence ?? {})
    .filter(([, v]) => v !== null)
    .map(([key, v]): Fact | null => {
      const known = FACTS[key];
      // A known key whose handler returns null is deliberately hidden (for example a flag that is off).
      return known ? known(v) : { label: key.replaceAll("_", " "), text: String(v) };
    })
    .filter((f): f is Fact => f !== null);
}

function HazardEvidence({ hazard, block }: { hazard: "flood" | "drought" | "heat"; block: HazardBlock }) {
  const items = facts(block);
  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between gap-3">
          <CardTitle>{HAZARD_LABELS[hazard]}</CardTitle>
          {block.score !== null && block.level ? (
            <span className="flex items-center gap-2">
              <span className="text-sm tabular-nums">{block.score}</span>
              <RiskBandBadge band={block.level} />
            </span>
          ) : null}
        </div>
        <CardDescription>{block.score !== null ? basisText(hazard, block) : (block.note ?? "Not available yet")}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        {block.score !== null ? <ScoreBar score={block.score} band={block.level} /> : null}
        {block.reasons && block.reasons.length > 0 ? (
          <div>
            <h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">Why</h3>
            <ul className="flex list-disc flex-col gap-1.5 pl-5 text-sm">
              {block.reasons.map((r) => (
                <li key={r.code}>{r.text}</li>
              ))}
            </ul>
          </div>
        ) : block.score !== null ? (
          <p className="text-sm text-muted-foreground">No single factor stands out for this hazard here.</p>
        ) : null}
        {items.length > 0 ? (
          <dl className="grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-2">
            {items.map((f) => (
              <div key={f.label} className="flex flex-col gap-1">
                <dt className="text-xs text-muted-foreground">{f.label}</dt>
                <dd className="text-sm font-medium">{f.text}</dd>
                {f.meter !== undefined ? (
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted" aria-hidden>
                    <div className="h-full rounded-full bg-forest" style={{ width: `${Math.min(100, Math.max(0, f.meter))}%` }} />
                  </div>
                ) : null}
              </div>
            ))}
          </dl>
        ) : null}
      </CardContent>
    </Card>
  );
}

export function EvidenceCards({ report }: { report: RiskReport }) {
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <HazardEvidence hazard="flood" block={report.breakdown.flood_risk} />
      <HazardEvidence hazard="drought" block={report.breakdown.drought_risk} />
      <HazardEvidence hazard="heat" block={report.breakdown.heat_stress} />
    </div>
  );
}
