import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { ConfidenceCounts } from "@/lib/analytics";
import { cn } from "@/lib/utils";

const ROWS = [
  { key: "HIGH", label: "High", bar: "bg-forest", note: "Sources agree and data is complete" },
  { key: "MEDIUM", label: "Medium", bar: "bg-sage", note: "Some gaps or disagreement" },
  { key: "LOW", label: "Low", bar: "bg-gold", note: "Treat with care, check the report" },
  { key: "unrated", label: "Not rated", bar: "bg-border", note: "Incomplete reports have no confidence" },
] as const;

/** How sure the model is, per report. Low confidence is worth a second look before a lending decision. */
export function ConfidenceCard({ counts, total, className }: { counts: ConfidenceCounts; total: number; className?: string }) {
  return (
    <Card className={cn("min-w-0", className)}>
      <CardHeader>
        <CardTitle>Confidence</CardTitle>
        <CardDescription>How much to trust each report.</CardDescription>
      </CardHeader>
      <CardContent>
        <ul className="flex flex-col gap-4">
          {ROWS.map((row) => (
            <li key={row.key}>
              <div className="flex items-baseline justify-between gap-3 text-sm">
                <span className="font-medium">{row.label}</span>
                <span className="text-xs text-muted-foreground tabular-nums">
                  {counts[row.key]} · {total ? Math.round((counts[row.key] / total) * 100) : 0}%
                </span>
              </div>
              <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-muted">
                <div className={cn("h-full rounded-full", row.bar)} style={{ width: `${total ? (counts[row.key] / total) * 100 : 0}%` }} />
              </div>
              <p className="mt-1 text-xs text-muted-foreground">{row.note}</p>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
