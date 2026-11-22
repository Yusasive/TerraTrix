"use client";

import { ExternalLink, Loader2, MapPin } from "lucide-react";
import Link from "next/link";
import { startTransition, useActionState, useState } from "react";

import { scoreLocation, type ScoreState } from "@/app/(app)/explorer/actions";
import { LocationMap, type Point } from "@/components/explorer/location-map";
import { ReportSummary } from "@/components/reports/report-summary";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { CROPS, cropLabel } from "@/lib/crops";
import { formatDate, placeName } from "@/lib/format";

const round = (n: number) => n.toFixed(5);

export function Explorer({ styleUrl, initial }: { styleUrl: string; initial?: { latitude: string; longitude: string } }) {
  const [state, action, pending] = useActionState<ScoreState, FormData>(scoreLocation, {});
  const [latitude, setLatitude] = useState(initial?.latitude ?? "");
  const [longitude, setLongitude] = useState(initial?.longitude ?? "");
  const [crop, setCrop] = useState<string>("maize");

  const lat = Number(latitude);
  const lng = Number(longitude);
  const point: Point | null =
    latitude !== "" && longitude !== "" && Number.isFinite(lat) && Number.isFinite(lng) ? { latitude: lat, longitude: lng } : null;
  const report = state.report;

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_24rem]">
      <div className="h-[28rem] lg:h-[calc(100vh-11rem)] lg:min-h-[32rem]">
        <LocationMap
          point={point}
          styleUrl={styleUrl}
          onPick={(la, lo) => {
            setLatitude(round(la));
            setLongitude(round(lo));
          }}
        />
      </div>

      <div className="flex flex-col gap-4">
        <Card>
          <CardHeader>
            <CardTitle>Score a location</CardTitle>
            <CardDescription>Click the map, or type the coordinates of a farm.</CardDescription>
          </CardHeader>
          <CardContent>
            {/* Not `action={...}`: React resets a form after its action, and that puts the crop
                back to the first option. Submitting by hand keeps what the user chose. */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const data = new FormData(e.currentTarget);
                startTransition(() => action(data));
              }}
              className="flex flex-col gap-4"
            >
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
                    autoComplete="off"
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
                    autoComplete="off"
                  />
                </div>
              </div>
              <div className="flex flex-col gap-1.5">
                <label htmlFor="crop" className="text-sm font-medium">
                  Crop
                </label>
                <select
                  id="crop"
                  name="crop"
                  value={crop}
                  onChange={(e) => setCrop(e.target.value)}
                  className="h-10 w-full rounded-md border border-input bg-card px-3 text-sm focus-visible:border-ring focus-visible:outline-none"
                >
                  {CROPS.map((c) => (
                    <option key={c.value} value={c.value}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </div>
              {state.error ? (
                <p role="alert" className="text-sm text-risk-extreme-fg">
                  {state.error}
                </p>
              ) : null}
              <Button type="submit" disabled={pending}>
                {pending ? <Loader2 aria-hidden className="animate-spin" /> : <MapPin aria-hidden />}
                {pending ? "Scoring…" : "Score this location"}
              </Button>
            </form>
          </CardContent>
        </Card>

        {report ? (
          <Card aria-live="polite">
            <CardHeader>
              <CardTitle>
                {cropLabel(report.crop.type)} · {placeName(report.location.state, report.location.lga)}
              </CardTitle>
              <CardDescription>
                Season {formatDate(report.crop.season_window.start)} to {formatDate(report.crop.season_window.end)}
                {report.metadata.processing_ms !== undefined ? ` · scored in ${report.metadata.processing_ms} ms` : ""}
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-5">
              <ReportSummary report={report} />
              <Button asChild variant="secondary">
                <Link href={`/reports/${report.report_id}`}>
                  View full report
                  <ExternalLink aria-hidden />
                </Link>
              </Button>
            </CardContent>
          </Card>
        ) : null}
      </div>
    </div>
  );
}
