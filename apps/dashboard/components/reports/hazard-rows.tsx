import { RiskBandBadge } from "@/components/ui/risk-band";
import type { HazardBlock, RiskReport } from "@/lib/api/types";
import { HAZARD_LABELS } from "@/lib/format";
import { BAND_STYLES } from "@/lib/risk";
import { cn } from "@/lib/utils";

export function ScoreBar({ score, band }: { score: number; band: HazardBlock["level"] }) {
  return (
    <div
      className="h-2 w-full overflow-hidden rounded-full bg-muted"
      role="meter"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={score}
    >
      <div className={cn("h-full rounded-full", band ? BAND_STYLES[band].fill : "bg-muted-foreground")} style={{ width: `${score}%` }} />
    </div>
  );
}

/** How precisely a hazard was measured, in words. */
export function basisText(key: "flood" | "drought" | "heat", block: HazardBlock): string {
  if (key === "flood") {
    return block.basis === "point_30m"
      ? "Exact location, 30 m"
      : "Area average, about 5 km² (not the exact plot)";
  }
  if (key === "drought") return "5 km grid";
  return "9 km grid";
}

const KEYS = [
  ["flood", "flood_risk"],
  ["drought", "drought_risk"],
  ["heat", "heat_stress"],
] as const;

export function HazardRows({ report }: { report: RiskReport }) {
  return (
    <ul className="flex flex-col gap-4">
      {KEYS.map(([key, field]) => {
        const block = report.breakdown[field];
        const dominant = report.risk_summary.dominant_hazard === key;
        return (
          <li key={key} className="flex flex-col gap-1.5">
            <div className="flex items-center justify-between gap-3">
              <span className="text-sm font-medium">
                {HAZARD_LABELS[key]}
                {dominant ? <span className="ml-2 text-xs font-normal text-muted-foreground">(highest)</span> : null}
              </span>
              {block.score !== null && block.level ? (
                <span className="flex items-center gap-2">
                  <span className="text-sm tabular-nums">{block.score}</span>
                  <RiskBandBadge band={block.level} />
                </span>
              ) : (
                <span className="text-xs text-muted-foreground">Not available yet</span>
              )}
            </div>
            {block.score !== null ? (
              <>
                <ScoreBar score={block.score} band={block.level} />
                <p className="text-xs text-muted-foreground">{basisText(key, block)}</p>
              </>
            ) : (
              <p className="text-xs text-muted-foreground">{block.note ?? "This hazard is not in the published data yet."}</p>
            )}
          </li>
        );
      })}
    </ul>
  );
}
