import { FileText, Layers, Map as MapIcon, MapPin } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { PageHeader } from "@/components/shell/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { RiskBandBadge } from "@/components/ui/risk-band";
import { RISK_BANDS } from "@/lib/risk";

export const metadata: Metadata = { title: "Overview" };

function greeting(now: Date) {
  // Users are in Nigeria; greet by Lagos time, not the server's clock.
  const hour = Number(new Intl.DateTimeFormat("en-NG", { hour: "numeric", hourCycle: "h23", timeZone: "Africa/Lagos" }).format(now));
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

const KPIS = [
  { label: "Total reports", hint: "Reports generated this month" },
  { label: "High + extreme risk", hint: "Share of reports in the top two bands" },
  { label: "Batch jobs", hint: "CSV and JSON uploads this month" },
];

export default function OverviewPage() {
  return (
    <>
      <PageHeader
        title={greeting(new Date())}
        description="Here's your climate risk workspace at a glance."
        actions={
          <>
            <Button variant="secondary" asChild>
              <Link href="/batch">
                <Layers aria-hidden />
                Upload batch
              </Link>
            </Button>
            <Button asChild>
              <Link href="/explorer">
                <MapPin aria-hidden />
                New risk report
              </Link>
            </Button>
          </>
        }
      />

      <section aria-label="Key figures" className="grid gap-4 sm:grid-cols-3">
        {KPIS.map((kpi) => (
          <Card key={kpi.label}>
            <CardContent className="flex flex-col gap-2">
              <p className="text-sm text-muted-foreground">{kpi.label}</p>
              <p className="text-3xl font-semibold tracking-tight" aria-label="No data yet">
                —
              </p>
              <p className="text-xs text-muted-foreground">{kpi.hint}</p>
            </CardContent>
          </Card>
        ))}
      </section>

      <section className="mt-4 grid gap-4 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <CardHeader>
            <CardTitle>Risk distribution</CardTitle>
            <CardDescription>Reports by composite risk band.</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-5">
            <div className="h-3 w-full rounded-full bg-muted" role="img" aria-label="No reports yet" />
            <ul className="flex flex-wrap gap-2">
              {RISK_BANDS.map((band) => (
                <li key={band}>
                  <RiskBandBadge band={band} />
                </li>
              ))}
            </ul>
            <EmptyState icon={FileText} title="No reports yet" className="py-6">
              Score a location in the risk explorer and the distribution appears here.
            </EmptyState>
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Nigeria portfolio heatmap</CardTitle>
            <CardDescription>Report counts by area, never exact farm points.</CardDescription>
          </CardHeader>
          <CardContent>
            <EmptyState icon={MapIcon} title="Map not available yet">
              The map turns on with the risk explorer.
            </EmptyState>
          </CardContent>
        </Card>
      </section>
    </>
  );
}
