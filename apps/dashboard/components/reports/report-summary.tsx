import { Info } from "lucide-react";

import { HazardRows } from "@/components/reports/hazard-rows";
import { Badge } from "@/components/ui/badge";
import { RiskBandBadge } from "@/components/ui/risk-band";
import type { RiskReport } from "@/lib/api/types";
import { CONFIDENCE_LABELS, HAZARD_LABELS } from "@/lib/format";

/** The headline of a report: composite, confidence, recommendation, the three hazards and notices. */
export function ReportSummary({ report }: { report: RiskReport }) {
  const { risk_summary: summary, recommendation } = report;
  const confidence = summary.confidence;
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        {summary.composite_score !== null && summary.risk_level ? (
          <div className="flex items-baseline gap-3">
            <span className="text-4xl font-semibold tabular-nums tracking-tight">{summary.composite_score}</span>
            <span className="text-sm text-muted-foreground">of 100</span>
            <RiskBandBadge band={summary.risk_level} />
          </div>
        ) : (
          <div className="flex flex-col">
            <span className="text-sm font-medium">No composite score yet</span>
            <span className="text-xs text-muted-foreground">It needs flood, drought and heat.</span>
          </div>
        )}
        {confidence ? (
          <Badge tone={confidence.level === "HIGH" ? "success" : confidence.level === "MEDIUM" ? "warning" : "error"}>
            Confidence: {CONFIDENCE_LABELS[confidence.level]} ({confidence.score.toFixed(2)})
          </Badge>
        ) : null}
      </div>

      {summary.dominant_hazard ? (
        <p className="text-sm text-muted-foreground">
          Driven mainly by <span className="font-medium text-foreground">{HAZARD_LABELS[summary.dominant_hazard].toLowerCase()}</span>.
        </p>
      ) : null}

      <HazardRows report={report} />

      {recommendation ? (
        <div className="rounded-md border border-border bg-muted/50 p-4">
          <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Suggested next step</p>
          <p className="mt-1 text-sm font-medium">{recommendation.label}</p>
          <p className="mt-2 text-xs text-muted-foreground">{recommendation.disclaimer}</p>
        </div>
      ) : null}

      {report.notices.length > 0 ? (
        <ul className="flex flex-col gap-2">
          {report.notices.map((n) => (
            <li key={n.code} className="flex gap-2 text-xs text-muted-foreground">
              <Info aria-hidden className="mt-0.5 size-3.5 shrink-0" />
              <span>{n.text}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
