import type { ReportListItem } from "@/lib/api/types";

const LAGOS = "Africa/Lagos";

/** "2026-11-22" for the Lagos calendar day of this instant. */
const dayKey = (d: Date): string => new Intl.DateTimeFormat("en-CA", { timeZone: LAGOS }).format(d);
const dayLabel = (d: Date): string => new Intl.DateTimeFormat("en-NG", { day: "numeric", month: "short", timeZone: LAGOS }).format(d);

export type DayCount = { key: string; label: string; count: number; today: boolean };

/** Reports per Lagos calendar day for the last `days` days, oldest first (zero days included). */
export function dailyCounts(reports: ReportListItem[], days: number, now: Date): DayCount[] {
  const counts = new Map<string, number>();
  for (const r of reports) {
    const k = dayKey(new Date(r.created_at));
    counts.set(k, (counts.get(k) ?? 0) + 1);
  }
  const today = dayKey(now);
  // Nigeria has no daylight saving, so stepping back in 24h blocks always lands on the previous calendar day.
  return Array.from({ length: days }, (_, i) => {
    const d = new Date(now.getTime() - (days - 1 - i) * 86_400_000);
    const key = dayKey(d);
    return { key, label: dayLabel(d), count: counts.get(key) ?? 0, today: key === today };
  });
}

export type Group = { label: string; count: number; average: number | null };

/** Count and average composite score per group, biggest group first. */
export function groupReports(reports: ReportListItem[], label: (r: ReportListItem) => string): Group[] {
  const groups = new Map<string, { count: number; sum: number; scored: number }>();
  for (const r of reports) {
    const g = groups.get(label(r)) ?? { count: 0, sum: 0, scored: 0 };
    g.count += 1;
    if (r.composite_score !== null) {
      g.sum += r.composite_score;
      g.scored += 1;
    }
    groups.set(label(r), g);
  }
  return [...groups]
    .map(([name, g]) => ({ label: name, count: g.count, average: g.scored ? Math.round(g.sum / g.scored) : null }))
    .sort((a, b) => b.count - a.count || a.label.localeCompare(b.label));
}

export type HazardStat = {
  key: "flood" | "drought" | "heat";
  label: string;
  /** Average score over the reports that have this hazard, null when none do. */
  average: number | null;
  /** Reports that have a score for this hazard. */
  withData: number;
  /** Reports where this hazard is the main driver of the composite. */
  dominant: number;
};

const HAZARDS = [
  { key: "flood", label: "Flood", score: (r: ReportListItem) => r.flood_score },
  { key: "drought", label: "Drought", score: (r: ReportListItem) => r.drought_score },
  { key: "heat", label: "Heat stress", score: (r: ReportListItem) => r.heat_score },
] as const;

/** Per-hazard average and "main driver" counts. Works on incomplete reports too: each hazard counts where it has data. */
export function hazardStats(reports: ReportListItem[]): HazardStat[] {
  return HAZARDS.map(({ key, label, score }) => {
    const scores = reports.map(score).filter((v): v is number => typeof v === "number");
    return {
      key,
      label,
      average: scores.length ? Math.round(scores.reduce((a, b) => a + b, 0) / scores.length) : null,
      withData: scores.length,
      dominant: reports.filter((r) => r.dominant_hazard === key).length,
    };
  });
}

export type ConfidenceCounts = { HIGH: number; MEDIUM: number; LOW: number; unrated: number };

export function confidenceCounts(reports: ReportListItem[]): ConfidenceCounts {
  const counts: ConfidenceCounts = { HIGH: 0, MEDIUM: 0, LOW: 0, unrated: 0 };
  for (const r of reports) counts[r.confidence_level ?? "unrated"] += 1;
  return counts;
}
