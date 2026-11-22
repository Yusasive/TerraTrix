import { ArrowLeft } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { EvidenceCards } from "@/components/reports/evidence";
import { ReportSummary } from "@/components/reports/report-summary";
import { PageHeader } from "@/components/shell/page-header";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiRequest } from "@/lib/api/server";
import type { RiskReport } from "@/lib/api/types";
import { accessToken, requireUser } from "@/lib/auth/session";
import { cropLabel } from "@/lib/crops";
import { bucketLabel, formatDate, formatDateTime, placeName, zoneLabel } from "@/lib/format";
import { cn } from "@/lib/utils";

export const metadata: Metadata = { title: "Report" };

const REPORT_ID = /^rpt_[0-9A-Z]{26}$/;

export default async function ReportPage({ params }: { params: Promise<{ id: string }> }) {
  await requireUser();
  const { id } = await params;
  if (!REPORT_ID.test(id)) notFound();
  const result = await apiRequest<{ data: RiskReport }>(`/api/v1/risk-report/${id}`, {
    accessToken: await accessToken(),
  });
  if (!result.ok) {
    if (result.problem.status === 404) notFound();
    throw new Error(result.problem.detail);
  }
  const report = result.data.data;
  const { location, crop, metadata: meta } = report;

  return (
    <>
      <PageHeader
        title={`${cropLabel(crop.type)} · ${placeName(location.state, location.lga)}`}
        description={
          <>
            Season {formatDate(crop.season_window.start)} to {formatDate(crop.season_window.end)}. Created{" "}
            {formatDateTime(report.created_at)}.
          </>
        }
        actions={
          <Link href="/reports" className={cn(buttonVariants({ variant: "secondary" }))}>
            <ArrowLeft aria-hidden />
            All reports
          </Link>
        }
      />
      <div className="flex flex-col gap-4">
        <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
          <Card>
            <CardHeader>
              <CardTitle>Risk summary</CardTitle>
              <CardDescription>
                {report.livemode ? "Live report" : <Badge tone="info">Test report</Badge>}
                {report.client_reference ? ` · Reference ${report.client_reference}` : ""}
              </CardDescription>
            </CardHeader>
            <CardContent>
              <ReportSummary report={report} />
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Location and crop</CardTitle>
            </CardHeader>
            <CardContent>
              <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
                <Item label="Coordinates (3 decimals)">
                  {location.latitude.toFixed(3)}, {location.longitude.toFixed(3)}
                </Item>
                <Item label="Zone">{zoneLabel(location.agro_ecological_zone)}</Item>
                <Item label="Planting window">{bucketLabel(crop.planting_bucket)}</Item>
                <Item label="Sensitive stage">
                  {crop.sensitive_stage.name}, {formatDate(crop.sensitive_stage.start)} to {formatDate(crop.sensitive_stage.end)}
                </Item>
                <Item label="History used">{meta.historical_years} seasons</Item>
                <Item label="Area cell">{location.h3_cell}</Item>
              </dl>
            </CardContent>
          </Card>
        </div>

        <h2 className="mt-2 text-lg font-semibold">Evidence</h2>
        <EvidenceCards report={report} />

        <Card>
          <CardHeader>
            <CardTitle>How this was produced</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-2 text-sm text-muted-foreground">
            <p>
              Model {meta.model_version}, data version {meta.data_version}. Sources: {meta.data_sources.join(", ")}.
            </p>
            <p>
              Scores rank this place against all of Nigeria&apos;s farmland: 0 is the least exposed, 100 the most. They are
              decision support, not a credit decision. The exact coordinates are held encrypted and deleted after your
              organization&apos;s retention period; only the rounded coordinates above are kept in the report.
            </p>
          </CardContent>
        </Card>
      </div>
    </>
  );
}

function Item({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="font-medium">{children}</dd>
    </div>
  );
}
