import { ArrowRight, FileText, Gauge, Hourglass, MapPin, ShieldAlert, Sprout, TriangleAlert, type LucideIcon } from "lucide-react";
import type { Metadata, Route } from "next";
import Link from "next/link";
import type { ReactNode } from "react";

import { ActivityChart } from "@/components/overview/activity-chart";
import { ConfidenceCard } from "@/components/overview/confidence-card";
import { HazardCard } from "@/components/overview/hazard-card";
import { BreakdownCard } from "@/components/overview/breakdown-card";
import { PageHeader } from "@/components/shell/page-header";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { RiskBandBadge } from "@/components/ui/risk-band";
import { apiRequest } from "@/lib/api/server";
import type { ReportListItem } from "@/lib/api/types";
import { accessToken, requireUser } from "@/lib/auth/session";
import { confidenceCounts, dailyCounts, groupReports, hazardStats } from "@/lib/analytics";
import { cropLabel } from "@/lib/crops";
import { formatDateTime, placeName } from "@/lib/format";
import { BAND_STYLES, RISK_BANDS, type RiskBand } from "@/lib/risk";
import { cn } from "@/lib/utils";

export const metadata: Metadata = { title: "Overview" };

// The list endpoint allows at most 100 rows per request. The overview summarizes those, the newest ones.
const SAMPLE = 100;

function greeting(now: Date) {
  // Users are in Nigeria; greet by Lagos time, not the server's clock.
  const hour = Number(new Intl.DateTimeFormat("en-NG", { hour: "numeric", hourCycle: "h23", timeZone: "Africa/Lagos" }).format(now));
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

function Kpi({ icon: Icon, label, value, hint, href }: { icon: LucideIcon; label: string; value: ReactNode; hint: string; href?: Route }) {
  const body = (
    <CardContent className="flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <p className="text-sm font-medium text-muted-foreground">{label}</p>
        <span className="flex size-8 items-center justify-center rounded-lg bg-muted text-forest">
          <Icon aria-hidden className="size-4" />
        </span>
      </div>
      <p className="text-3xl font-semibold tracking-tight tabular-nums">{value}</p>
      <p className="text-xs text-muted-foreground">{hint}</p>
    </CardContent>
  );
  return href ? (
    <Link href={href} className="block rounded-lg transition-shadow hover:shadow-md focus-visible:outline-offset-2">
      <Card className="h-full">{body}</Card>
    </Link>
  ) : (
    <Card>{body}</Card>
  );
}

function ReportRow({ r, compact = false }: { r: ReportListItem; compact?: boolean }) {
  return (
    <li>
      <Link
        href={`/reports/${r.report_id}`}
        className="flex items-center gap-3 px-5 py-3 transition-colors hover:bg-muted/50 focus-visible:outline-offset-[-2px]"
      >
        <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-muted text-forest">
          <Sprout aria-hidden className="size-4" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-medium">{placeName(r.state, r.lga)}</span>
          <span className="block truncate text-xs text-muted-foreground">
            {compact ? cropLabel(r.crop_type) : `${cropLabel(r.crop_type)} · ${formatDateTime(r.created_at)}`}
          </span>
        </span>
        {r.risk_level && r.composite_score !== null ? (
          <span className="flex shrink-0 items-center gap-2">
            <span className="hidden text-sm font-semibold tabular-nums sm:inline">{r.composite_score}</span>
            <RiskBandBadge band={r.risk_level} />
          </span>
        ) : (
          <span className="shrink-0 text-xs text-muted-foreground">Incomplete</span>
        )}
      </Link>
    </li>
  );
}

const STEPS = [
  { title: "Pick a location and crop", body: "Click the map or enter coordinates in the risk explorer." },
  { title: "Read the report", body: "Flood, drought and heat scores, a confidence level and a suggested next step." },
  { title: "Use it in your workflow", body: "Create an API key to score locations from your own systems." },
];

export default async function OverviewPage() {
  const me = await requireUser();
  const result = await apiRequest<{ data: ReportListItem[]; next_cursor: string | null }>(
    `/api/v1/risk-reports?limit=${SAMPLE}`,
    { accessToken: await accessToken() },
  );

  const firstName = me.user.name.trim().split(/\s+/)[0];
  const header = (
    <PageHeader
      title={`${greeting(new Date())}, ${firstName}`}
      description={`Climate risk at a glance for ${me.organization.organization_name}.`}
      actions={
        <>
          <Button variant="secondary" asChild>
            <Link href="/reports">
              <FileText aria-hidden />
              All reports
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
  );

  if (!result.ok) {
    return (
      <>
        {header}
        <Card>
          <EmptyState icon={TriangleAlert} title="Your figures could not be loaded" className="py-16">
            {result.problem.detail} Reload the page to try again.
          </EmptyState>
        </Card>
      </>
    );
  }

  const reports = result.data.data;
  const more = result.data.next_cursor !== null;

  const latest = reports[0];
  if (!latest) {
    return (
      <>
        {header}
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Get your first risk report</CardTitle>
            <CardDescription>It takes under a minute. Your figures and charts appear here once you have reports.</CardDescription>
          </CardHeader>
          <CardContent>
            <ol className="grid gap-4 sm:grid-cols-3">
              {STEPS.map((s, i) => (
                <li key={s.title} className="rounded-lg border border-border bg-background p-4">
                  <span className="flex size-7 items-center justify-center rounded-full bg-forest text-xs font-semibold text-white">{i + 1}</span>
                  <p className="mt-3 text-sm font-semibold">{s.title}</p>
                  <p className="mt-1 text-sm text-muted-foreground">{s.body}</p>
                </li>
              ))}
            </ol>
            <div className="mt-6 flex flex-wrap gap-2">
              <Link href="/explorer" className={buttonVariants({ variant: "primary" })}>
                <MapPin aria-hidden />
                Open the risk explorer
              </Link>
              <Link href="/developers" className={buttonVariants({ variant: "secondary" })}>
                Create an API key
              </Link>
            </div>
          </CardContent>
        </Card>
      </>
    );
  }

  const scored = reports.filter((r): r is ReportListItem & { risk_level: RiskBand; composite_score: number } => r.risk_level !== null && r.composite_score !== null);
  const counts = Object.fromEntries(RISK_BANDS.map((b) => [b, scored.filter((r) => r.risk_level === b).length])) as Record<RiskBand, number>;
  const top = counts.HIGH + counts.EXTREME;
  const topShare = scored.length ? Math.round((top / scored.length) * 100) : 0;
  const average = scored.length ? Math.round(scored.reduce((sum, r) => sum + r.composite_score, 0) / scored.length) : null;
  const attention = scored.filter((r) => r.risk_level === "HIGH" || r.risk_level === "EXTREME").slice(0, 4);
  const hazards = hazardStats(reports);
  const confidence = confidenceCounts(reports);
  const days = dailyCounts(reports, 14, new Date());
  const crops = groupReports(reports, (r) => cropLabel(r.crop_type));
  const states = groupReports(reports, (r) => r.state);
  const basis = more ? `your ${reports.length} newest reports` : `all ${reports.length} of your reports`;

  return (
    <>
      {header}

      <section aria-label="Key figures" className="grid gap-4 sm:grid-cols-3">
        <Kpi icon={FileText} label="Reports" value={more ? `${reports.length}+` : reports.length} hint="Generated by your organization" href="/reports" />
        <Kpi
          icon={ShieldAlert}
          label="High and extreme risk"
          value={scored.length ? `${topShare}%` : "–"}
          hint={scored.length ? `${top} of ${scored.length} scored reports` : "No scored reports yet"}
        />
        <Kpi
          icon={Gauge}
          label="Average risk score"
          value={average ?? "–"}
          hint={average === null ? "No scored reports yet" : "Out of 100, lower is safer"}
        />
      </section>

      <section className="mt-4 grid gap-4 lg:grid-cols-5">
        <Card className="min-w-0 lg:col-span-3">
          <CardHeader>
            <CardTitle>Risk distribution</CardTitle>
            <CardDescription>
              {scored.length ? `Share of ${basis} in each risk band.` : "Fills in once a report has a risk score."}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-5">
            {scored.length === 0 ? (
              <div className="flex items-start gap-4 rounded-lg border border-dashed border-border bg-background p-5">
                <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-risk-moderate-bg text-risk-moderate-fg">
                  <Hourglass aria-hidden className="size-5" />
                </span>
                <div className="flex flex-col gap-1">
                  <p className="text-sm font-semibold">
                    {reports.length === 1 ? "Your report has no risk score yet" : `None of your ${reports.length} reports has a risk score yet`}
                  </p>
                  <p className="text-sm text-muted-foreground">
                    A report is incomplete when the data version has no hazard data for that location or crop. Open one to see which hazards are missing, or try a location with full coverage.
                  </p>
                  <div className="mt-2 flex flex-wrap gap-2">
                    <Link href={`/reports/${latest.report_id}`} className={buttonVariants({ variant: "secondary", size: "sm" })}>
                      Open latest report
                    </Link>
                    <Link href="/explorer" className={buttonVariants({ variant: "ghost", size: "sm" })}>
                      Score another location
                    </Link>
                  </div>
                </div>
              </div>
            ) : (
              <>
                <div
                  className="flex h-3 w-full overflow-hidden rounded-full bg-muted"
                  role="img"
                  aria-label={RISK_BANDS.map((b) => `${BAND_STYLES[b].label}: ${counts[b]}`).join(", ")}
                >
                  {RISK_BANDS.map((b) =>
                    counts[b] ? <span key={b} className={cn("h-full", BAND_STYLES[b].fill)} style={{ width: `${(counts[b] / scored.length) * 100}%` }} /> : null,
                  )}
                </div>
                <ul className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {RISK_BANDS.map((b) => (
                    <li key={b} className="rounded-lg border border-border p-3">
                      <RiskBandBadge band={b} />
                      <p className="mt-2 text-2xl font-semibold tabular-nums">{counts[b]}</p>
                      <p className="text-xs text-muted-foreground tabular-nums">{Math.round((counts[b] / scored.length) * 100)}% of reports</p>
                    </li>
                  ))}
                </ul>
              </>
            )}
            <div>
              <div className="mb-1.5 flex items-center justify-between text-xs text-muted-foreground">
                <span>Scoring coverage</span>
                <span className="tabular-nums">
                  {scored.length} scored · {reports.length - scored.length} incomplete
                </span>
              </div>
              <div
                className="flex h-1.5 overflow-hidden rounded-full bg-border"
                role="img"
                aria-label={`${scored.length} of ${reports.length} reports have a risk score`}
              >
                <span className="h-full bg-forest" style={{ width: `${(scored.length / reports.length) * 100}%` }} />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card className="min-w-0 lg:col-span-2">
          <CardHeader>
            <CardTitle>Needs attention</CardTitle>
            <CardDescription>Latest high and extreme risk locations.</CardDescription>
          </CardHeader>
          <CardContent className="px-0 pb-2">
            {attention.length ? (
              <ul className="divide-y divide-border">
                {attention.map((r) => (
                  <ReportRow key={r.report_id} r={r} compact />
                ))}
              </ul>
            ) : (
              <EmptyState icon={ShieldAlert} title={scored.length ? "Nothing urgent" : "Nothing to rank yet"} className="py-8">
                {scored.length
                  ? "None of your recent reports are in the high or extreme bands."
                  : "Locations show up here once their reports have a risk score."}
              </EmptyState>
            )}
          </CardContent>
        </Card>
      </section>

      <section aria-label="Hazards and confidence" className="mt-4 grid gap-4 lg:grid-cols-5">
        <HazardCard stats={hazards} total={reports.length} className="lg:col-span-3" />
        <ConfidenceCard counts={confidence} total={reports.length} className="lg:col-span-2" />
      </section>

      <section aria-label="Analytics" className="mt-4 grid gap-4 lg:grid-cols-5">
        <ActivityChart days={days} className="lg:col-span-3" />
        <BreakdownCard crops={crops} states={states} total={reports.length} className="lg:col-span-2" />
      </section>

      <section className="mt-4">
        <Card className="min-w-0">
          <CardHeader className="flex-row items-center justify-between gap-3">
            <div className="flex flex-col gap-1">
              <CardTitle>Recent reports</CardTitle>
              <CardDescription>Your latest risk reports, newest first.</CardDescription>
            </div>
            <Link href="/reports" className="inline-flex shrink-0 items-center gap-1 text-sm font-medium whitespace-nowrap text-forest underline-offset-4 hover:underline">
              View all
              <ArrowRight aria-hidden className="size-4" />
            </Link>
          </CardHeader>
          <CardContent className="px-0 pb-2">
            <ul className="divide-y divide-border">
              {reports.slice(0, 5).map((r) => (
                <ReportRow key={r.report_id} r={r} />
              ))}
            </ul>
          </CardContent>
        </Card>
      </section>
    </>
  );
}
