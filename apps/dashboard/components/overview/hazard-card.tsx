import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { HazardStat } from "@/lib/analytics";
import { cn } from "@/lib/utils";

/** Average score per hazard, with how many reports have data for it and how often it is the main driver. */
export function HazardCard({ stats, total, className }: { stats: HazardStat[]; total: number; className?: string }) {
  return (
    <Card className={cn("min-w-0", className)}>
      <CardHeader>
        <CardTitle>Hazard profile</CardTitle>
        <CardDescription>Average score per hazard across your reports. Higher means more risk.</CardDescription>
      </CardHeader>
      <CardContent>
        <ul className="flex flex-col gap-5">
          {stats.map((h) => (
            <li key={h.key}>
              <div className="flex items-baseline justify-between gap-3">
                <span className="text-sm font-medium">{h.label}</span>
                <span className="text-sm font-semibold tabular-nums">{h.average ?? "No data"}</span>
              </div>
              <div
                className="mt-1.5 h-2 overflow-hidden rounded-full bg-muted"
                role="img"
                aria-label={h.average === null ? `${h.label}: no data` : `${h.label}: average ${h.average} out of 100`}
              >
                {h.average !== null ? <div className="h-full rounded-full bg-forest" style={{ width: `${h.average}%` }} /> : null}
              </div>
              <p className="mt-1.5 text-xs text-muted-foreground tabular-nums">
                {h.withData} of {total} reports have data
                {h.dominant > 0 ? ` · main driver in ${h.dominant}` : ""}
              </p>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
