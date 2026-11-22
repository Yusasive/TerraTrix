import { FileText, MapPin } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { PageHeader } from "@/components/shell/page-header";
import { buttonVariants } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { RiskBandBadge } from "@/components/ui/risk-band";
import { apiRequest } from "@/lib/api/server";
import type { ReportListItem } from "@/lib/api/types";
import { accessToken, requireUser } from "@/lib/auth/session";
import { cropLabel } from "@/lib/crops";
import { formatDateTime, placeName } from "@/lib/format";
import { cn } from "@/lib/utils";

export const metadata: Metadata = { title: "Reports" };

const PAGE = 25;

export default async function ReportsPage({ searchParams }: { searchParams: Promise<{ cursor?: string | string[] }> }) {
  await requireUser();
  const raw = (await searchParams).cursor;
  const cursor = (Array.isArray(raw) ? raw[0] : raw)?.slice(0, 200);
  const query = new URLSearchParams({ limit: String(PAGE) });
  if (cursor) query.set("cursor", cursor);
  const result = await apiRequest<{ data: ReportListItem[]; next_cursor: string | null }>(
    `/api/v1/risk-reports?${query}`,
    { accessToken: await accessToken() },
  );

  const header = (
    <PageHeader
      title="Reports"
      description="Every risk report your organization has generated."
      actions={
        <Link href="/explorer" className={cn(buttonVariants({ variant: "primary" }))}>
          <MapPin aria-hidden />
          Score a location
        </Link>
      }
    />
  );

  if (!result.ok) {
    return (
      <>
        {header}
        <Card>
          <EmptyState icon={FileText} title="Reports could not be loaded" className="py-16">
            {result.problem.detail}
          </EmptyState>
        </Card>
      </>
    );
  }

  const { data: reports, next_cursor: next } = result.data;
  if (reports.length === 0) {
    return (
      <>
        {header}
        <Card>
          <EmptyState icon={FileText} title="No reports yet" className="py-16">
            Reports from the explorer and the API appear here.
          </EmptyState>
        </Card>
      </>
    );
  }

  return (
    <>
      {header}
      <Card className="overflow-x-auto">
        <table className="w-full min-w-[40rem] text-sm">
          <thead>
            <tr className="border-b border-border text-left text-xs text-muted-foreground">
              <th className="px-5 py-3 font-medium">When</th>
              <th className="px-5 py-3 font-medium">Place</th>
              <th className="px-5 py-3 font-medium">Crop</th>
              <th className="px-5 py-3 font-medium">Risk</th>
              <th className="px-5 py-3 font-medium">Reference</th>
            </tr>
          </thead>
          <tbody>
            {reports.map((r) => (
              <tr key={r.report_id} className="border-b border-border last:border-0 hover:bg-muted/40">
                <td className="px-5 py-3 whitespace-nowrap">
                  <Link href={`/reports/${r.report_id}`} className="font-medium text-forest underline-offset-4 hover:underline">
                    {formatDateTime(r.created_at)}
                  </Link>
                </td>
                <td className="px-5 py-3">{placeName(r.state, r.lga)}</td>
                <td className="px-5 py-3">{cropLabel(r.crop_type)}</td>
                <td className="px-5 py-3">
                  {r.risk_level && r.composite_score !== null ? (
                    <span className="flex items-center gap-2">
                      <span className="tabular-nums">{r.composite_score}</span>
                      <RiskBandBadge band={r.risk_level} />
                    </span>
                  ) : (
                    <span className="text-muted-foreground">Incomplete</span>
                  )}
                </td>
                <td className="px-5 py-3 text-muted-foreground">{r.client_reference ?? "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      {next ? (
        <div className="mt-4 flex justify-center">
          <Link
            href={`/reports?cursor=${encodeURIComponent(next)}`}
            className={cn(buttonVariants({ variant: "secondary" }))}
          >
            Older reports
          </Link>
        </div>
      ) : null}
    </>
  );
}
