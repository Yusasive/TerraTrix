import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { Group } from "@/lib/analytics";
import { cn } from "@/lib/utils";

function Rows({ groups, total }: { groups: Group[]; total: number }) {
  const top = groups[0]?.count ?? 1;
  return (
    <ul className="flex flex-col gap-3">
      {groups.map((g) => (
        <li key={g.label}>
          <div className="flex items-baseline justify-between gap-3 text-sm">
            <span className="min-w-0 truncate font-medium">{g.label}</span>
            <span className="shrink-0 text-xs text-muted-foreground tabular-nums">
              {g.count} · {Math.round((g.count / total) * 100)}%{g.average !== null ? ` · avg ${g.average}` : ""}
            </span>
          </div>
          <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-muted">
            <div className="h-full rounded-full bg-forest" style={{ width: `${(g.count / top) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

/** Two short ranked lists (crops and states) in one card. */
export function BreakdownCard({ crops, states, total, className }: { crops: Group[]; states: Group[]; total: number; className?: string }) {
  return (
    <Card className={cn("min-w-0", className)}>
      <CardHeader>
        <CardTitle>Where and what</CardTitle>
        <CardDescription>Your reports by crop and by state.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-6">
        <div>
          <h3 className="mb-3 text-xs font-semibold tracking-wider text-muted-foreground uppercase">Crops</h3>
          <Rows groups={crops.slice(0, 4)} total={total} />
        </div>
        <div>
          <h3 className="mb-3 text-xs font-semibold tracking-wider text-muted-foreground uppercase">States</h3>
          <Rows groups={states.slice(0, 4)} total={total} />
        </div>
      </CardContent>
    </Card>
  );
}
