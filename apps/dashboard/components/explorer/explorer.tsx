"use client";

import { ArrowRight, Crosshair, Info, Loader2, MapPin, MousePointerClick, RotateCcw, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { startTransition, useActionState, useEffect, useRef, useState, type ClipboardEvent } from "react";

import { scoreLocation, type ScoreState } from "@/app/(app)/explorer/actions";
import { LocationMap, type Point } from "@/components/explorer/location-map";
import { ReportSummary } from "@/components/reports/report-summary";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { inNigeria, parseCoordinates } from "@/lib/coordinates";
import { CROPS, cropLabel } from "@/lib/crops";
import { formatDate, placeName, zoneLabel } from "@/lib/format";
import { cn } from "@/lib/utils";

const round = (n: number) => n.toFixed(5);
const shortCrop = (label: string) => label.split(" (")[0] ?? label;
const keyOf = (latitude: string, longitude: string, crop: string) => `${latitude}|${longitude}|${crop}`;

// Well-known farming areas, one per zone, to try the explorer without knowing coordinates.
const EXAMPLES = [
  { label: "Kano", latitude: "12.00000", longitude: "8.52000" },
  { label: "Kaduna", latitude: "10.52000", longitude: "7.44000" },
  { label: "Mokwa", latitude: "9.29000", longitude: "5.05000" },
  { label: "Makurdi", latitude: "7.73000", longitude: "8.54000" },
];

type Initial = { latitude: string; longitude: string };

export function Explorer({ styleUrl, initial, query }: { styleUrl: string; initial?: Initial; query?: string }) {
  const [state, action, pending] = useActionState<ScoreState, FormData>(scoreLocation, {});
  const [latitude, setLatitude] = useState(initial?.latitude ?? "");
  const [longitude, setLongitude] = useState(initial?.longitude ?? "");
  const [crop, setCrop] = useState<string>("maize");
  const [submitted, setSubmitted] = useState<string | null>(null);
  const [geo, setGeo] = useState<{ busy: boolean; error?: string }>({ busy: false });
  const result = useRef<HTMLDivElement>(null);

  const lat = Number(latitude);
  const lng = Number(longitude);
  const point: Point | null =
    latitude !== "" && longitude !== "" && Number.isFinite(lat) && Number.isFinite(lng) ? { latitude: lat, longitude: lng } : null;
  const report = state.report;
  const current = keyOf(latitude, longitude, crop);
  const stale = Boolean(report) && submitted !== current;
  const outside = point !== null && !inNigeria(point.latitude, point.longitude);

  // On phones the result sits under the map and form: bring it into view when it arrives.
  useEffect(() => {
    if (report && window.matchMedia("(max-width: 1023px)").matches) {
      result.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [report]);

  function setPoint(la: string, lo: string) {
    setLatitude(la);
    setLongitude(lo);
  }

  /** Pasting "12.0, 8.52" into either box fills both. */
  function onPaste(e: ClipboardEvent<HTMLInputElement>) {
    const parsed = parseCoordinates(e.clipboardData.getData("text"));
    if (!parsed) return;
    e.preventDefault();
    setPoint(String(parsed.latitude), String(parsed.longitude));
  }

  function locateMe() {
    if (!("geolocation" in navigator)) {
      setGeo({ busy: false, error: "This browser cannot share its location." });
      return;
    }
    setGeo({ busy: true });
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setPoint(round(pos.coords.latitude), round(pos.coords.longitude));
        setGeo({ busy: false });
      },
      (err) =>
        setGeo({
          busy: false,
          error: err.code === err.PERMISSION_DENIED ? "Location access was blocked. Allow it in the browser, or click the map." : "Your location could not be found. Click the map instead.",
        }),
      { enableHighAccuracy: true, timeout: 10_000 },
    );
  }

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_26rem]">
      <div className="relative h-[24rem] sm:h-[28rem] lg:sticky lg:top-20 lg:h-[calc(100dvh-11rem)] lg:min-h-[32rem]">
        <LocationMap point={point} styleUrl={styleUrl} onPick={(la, lo) => setPoint(round(la), round(lo))} />

        {!point ? (
          <div className="pointer-events-none absolute top-3 left-3 flex items-center gap-2 rounded-full bg-card/95 px-3 py-1.5 text-xs font-medium shadow-card ring-1 ring-border">
            <MousePointerClick aria-hidden className="size-4 text-forest" />
            Click anywhere in Nigeria to drop a pin
          </div>
        ) : null}

        {point && (!report || stale) ? (
          <div className="absolute inset-x-3 bottom-10 flex flex-wrap items-center justify-between gap-3 rounded-lg bg-card/95 p-3 shadow-card ring-1 ring-border sm:inset-x-auto sm:left-3 sm:max-w-md">
            <div className="flex min-w-0 items-center gap-2">
              <MapPin aria-hidden className="size-4 shrink-0 text-forest" />
              <span className="truncate text-sm tabular-nums">
                {Number(latitude).toFixed(4)}, {Number(longitude).toFixed(4)}
              </span>
            </div>
            <Button type="submit" form="score-form" size="sm" disabled={pending}>
              {pending ? <Loader2 aria-hidden className="animate-spin" /> : null}
              {pending ? "Scoring…" : `Score for ${shortCrop(cropLabel(crop)).toLowerCase()}`}
            </Button>
          </div>
        ) : null}
      </div>

      <div className="flex min-w-0 flex-col gap-4">
        <Card>
          <CardHeader>
            <CardTitle>Score a location</CardTitle>
            <CardDescription>Click the map, type or paste coordinates, or use your location.</CardDescription>
          </CardHeader>
          <CardContent>
            {/* Not `action={...}`: React resets a form after its action, and that puts the crop
                back to the first option. Submitting by hand keeps what the user chose. */}
            <form
              id="score-form"
              onSubmit={(e) => {
                e.preventDefault();
                const data = new FormData(e.currentTarget);
                setSubmitted(current);
                startTransition(() => action(data));
              }}
              className="flex flex-col gap-5"
            >
              <div className="flex flex-col gap-2">
                <div className="grid grid-cols-2 gap-3">
                  <div className="flex flex-col gap-1.5">
                    <label htmlFor="latitude" className="text-sm font-medium">
                      Latitude
                    </label>
                    <Input
                      id="latitude"
                      name="latitude"
                      inputMode="decimal"
                      placeholder="12.0001"
                      value={latitude}
                      onChange={(e) => setLatitude(e.target.value)}
                      onPaste={onPaste}
                      autoComplete="off"
                      className="tabular-nums"
                    />
                  </div>
                  <div className="flex flex-col gap-1.5">
                    <label htmlFor="longitude" className="text-sm font-medium">
                      Longitude
                    </label>
                    <Input
                      id="longitude"
                      name="longitude"
                      inputMode="decimal"
                      placeholder="8.5204"
                      value={longitude}
                      onChange={(e) => setLongitude(e.target.value)}
                      onPaste={onPaste}
                      autoComplete="off"
                      className="tabular-nums"
                    />
                  </div>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <button
                    type="button"
                    onClick={locateMe}
                    disabled={geo.busy}
                    className="inline-flex items-center gap-1.5 rounded-md text-sm font-medium text-forest underline-offset-4 hover:underline disabled:opacity-60"
                  >
                    {geo.busy ? <Loader2 aria-hidden className="size-4 animate-spin" /> : <Crosshair aria-hidden className="size-4" />}
                    {geo.busy ? "Finding you…" : "Use my location"}
                  </button>
                  {point ? (
                    <button
                      type="button"
                      onClick={() => setPoint("", "")}
                      className="inline-flex items-center gap-1 text-xs text-muted-foreground underline-offset-4 hover:text-foreground hover:underline"
                    >
                      <RotateCcw aria-hidden className="size-3.5" />
                      Clear
                    </button>
                  ) : null}
                </div>
                {geo.error ? <p className="text-xs text-risk-extreme-fg">{geo.error}</p> : null}
                {outside ? (
                  <p className="flex items-start gap-1.5 text-xs text-risk-moderate-fg">
                    <TriangleAlert aria-hidden className="mt-0.5 size-3.5 shrink-0" />
                    This point looks outside Nigeria. Only Nigeria is covered.
                  </p>
                ) : null}
              </div>

              <fieldset className="flex flex-col gap-2">
                <legend className="mb-2 text-sm font-medium">Crop</legend>
                <div className="grid grid-cols-3 gap-2">
                  {CROPS.map((c) => (
                    <label
                      key={c.value}
                      title={c.label}
                      className={cn(
                        "flex h-9 cursor-pointer items-center justify-center rounded-md border border-input bg-card px-2 text-sm font-medium transition-colors hover:border-forest/60",
                        "has-[:checked]:border-forest has-[:checked]:bg-forest has-[:checked]:text-white",
                        "has-[:focus-visible]:ring-4 has-[:focus-visible]:ring-ring/20",
                      )}
                    >
                      <input
                        type="radio"
                        name="crop"
                        value={c.value}
                        checked={crop === c.value}
                        onChange={() => setCrop(c.value)}
                        className="sr-only"
                      />
                      {shortCrop(c.label)}
                    </label>
                  ))}
                </div>
              </fieldset>

              {state.error && !pending ? (
                <p role="alert" className="flex items-start gap-2 rounded-md bg-risk-extreme-bg p-3 text-sm text-risk-extreme-fg">
                  <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0" />
                  {state.error}
                </p>
              ) : null}

              <Button type="submit" disabled={pending || !point}>
                {pending ? <Loader2 aria-hidden className="animate-spin" /> : <MapPin aria-hidden />}
                {pending ? "Scoring…" : point ? "Score this location" : "Pick a location first"}
              </Button>
            </form>
          </CardContent>
        </Card>

        <div ref={result} className="scroll-mt-20" aria-live="polite">
          {pending ? (
            <ResultSkeleton crop={cropLabel(crop)} />
          ) : report ? (
            <Card className={cn("transition-opacity", stale && "opacity-70")}>
              <CardHeader>
                <CardTitle className="text-base">{placeName(report.location.state, report.location.lga)}</CardTitle>
                <CardDescription>
                  {cropLabel(report.crop.type)} · {zoneLabel(report.location.agro_ecological_zone)}
                </CardDescription>
                <p className="text-xs text-muted-foreground tabular-nums">
                  Season {formatDate(report.crop.season_window.start)} to {formatDate(report.crop.season_window.end)}
                </p>
              </CardHeader>
              <CardContent className="flex flex-col gap-5">
                {stale ? (
                  <div className="flex items-start gap-2 rounded-md border border-gold/50 bg-risk-moderate-bg p-3 text-sm text-risk-moderate-fg">
                    <Info aria-hidden className="mt-0.5 size-4 shrink-0" />
                    <span>You changed the location or crop. This result is for the previous choice. Score again to update it.</span>
                  </div>
                ) : null}
                <ReportSummary report={report} />
                <Button asChild variant="secondary">
                  <Link href={`/reports/${report.report_id}`}>
                    Open full report
                    <ArrowRight aria-hidden />
                  </Link>
                </Button>
              </CardContent>
            </Card>
          ) : (
            <Card>
              <CardHeader>
                <CardTitle>Not sure where to start?</CardTitle>
                <CardDescription>Try a well-known farming area. You can change the crop before scoring.</CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-5">
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                  {EXAMPLES.map((ex) => (
                    <button
                      key={ex.label}
                      type="button"
                      onClick={() => setPoint(ex.latitude, ex.longitude)}
                      className={cn(
                        "inline-flex items-center justify-center gap-1.5 rounded-full border border-input bg-card px-3 py-1.5 text-sm transition-colors hover:border-forest hover:text-forest",
                        latitude === ex.latitude && longitude === ex.longitude && "border-forest bg-forest/5 text-forest",
                      )}
                    >
                      <MapPin aria-hidden className="size-3.5" />
                      {ex.label}
                    </button>
                  ))}
                </div>
                <div className="rounded-md bg-muted/60 p-4 text-sm">
                  <p className="font-medium">What you get</p>
                  <ul className="mt-2 flex list-disc flex-col gap-1 pl-5 text-muted-foreground">
                    <li>Flood, drought and heat scores from 0 (low) to 100 (high risk)</li>
                    <li>A combined score, a confidence level and a suggested next step</li>
                    <li>A saved report you can open, share or fetch with the API</li>
                  </ul>
                </div>
              </CardContent>
            </Card>
          )}
          {query ? <QueryNotice query={query} /> : null}
        </div>
      </div>
    </div>
  );
}

function ResultSkeleton({ crop }: { crop: string }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <Loader2 aria-hidden className="size-4 animate-spin text-forest" />
          Scoring {crop.toLowerCase()}…
        </CardTitle>
        <CardDescription>Reading flood, drought and heat data for this place.</CardDescription>
      </CardHeader>
      <CardContent className="flex animate-pulse flex-col gap-4" aria-hidden>
        <div className="h-10 w-32 rounded-md bg-muted" />
        {[0, 1, 2].map((i) => (
          <div key={i} className="flex flex-col gap-2">
            <div className="h-3 w-24 rounded bg-muted" />
            <div className="h-2 w-full rounded-full bg-muted" />
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

/** The top-bar search lands here with ?q=. Coordinates are handled by the page; anything else gets an honest note. */
function QueryNotice({ query }: { query: string }) {
  return (
    <p className="mt-4 flex items-start gap-2 rounded-md border border-border bg-card p-3 text-sm text-muted-foreground">
      <Info aria-hidden className="mt-0.5 size-4 shrink-0" />
      <span>
        Search by place name is not available yet, so “{query}” was not looked up. Enter coordinates such as <span className="tabular-nums">12.0, 8.52</span>, or click the map.
      </span>
    </p>
  );
}
