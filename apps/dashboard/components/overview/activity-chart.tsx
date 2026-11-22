import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { DayCount } from "@/lib/analytics";
import { cn } from "@/lib/utils";

/** Reports per day as plain bars. The numbers are also in the text summary, so the chart is not the only way to read them. */
export function ActivityChart({ days, className }: { days: DayCount[]; className?: string }) {
  const [first] = days;
  if (!first) return null;
  const max = Math.max(1, ...days.map((d) => d.count));
  const total = days.reduce((sum, d) => sum + d.count, 0);
  const busiest = days.reduce((best, d) => (d.count > best.count ? d : best), first);
  return (
    <Card className={cn("min-w-0", className)}>
      <CardHeader>
        <CardTitle>Report activity</CardTitle>
        <CardDescription>
          {total === 0
            ? `No reports in the last ${days.length} days.`
            : `${total} ${total === 1 ? "report" : "reports"} in the last ${days.length} days. Busiest day: ${busiest.label} (${busiest.count}).`}
        </CardDescription>
      </CardHeader>
      <CardContent>
        <div role="img" aria-label={days.map((d) => `${d.label}: ${d.count}`).join(", ")} className="flex h-36 items-end gap-1.5">
          {days.map((d) => (
            <div key={d.key} title={`${d.label}: ${d.count}`} className="flex h-full min-w-0 flex-1 flex-col justify-end">
              {d.count > 0 ? <span className="mb-1 text-center text-[10px] font-medium text-muted-foreground tabular-nums">{d.count}</span> : null}
              <span
                className={cn("w-full rounded-t-sm", d.count === 0 ? "bg-muted" : d.today ? "bg-gold" : "bg-forest")}
                style={{ height: d.count === 0 ? "3px" : `${Math.max(8, (d.count / max) * 100)}%` }}
              />
            </div>
          ))}
        </div>
        <div aria-hidden className="mt-2 flex justify-between text-[11px] text-muted-foreground">
          <span>{first.label}</span>
          <span>Today</span>
        </div>
      </CardContent>
    </Card>
  );
}
