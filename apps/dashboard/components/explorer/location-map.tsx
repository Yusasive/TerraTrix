"use client";

import "maplibre-gl/dist/maplibre-gl.css";

import { MapPinOff } from "lucide-react";
import type { Map as MapLibreMap, Marker } from "maplibre-gl";
import { useEffect, useRef, useState } from "react";

export type Point = { latitude: number; longitude: number };

const NIGERIA: [[number, number], [number, number]] = [
  [2.7, 4.2],
  [14.7, 13.9],
];
// Nigeria with a margin, so a point near the border can still be picked.
const BOUNDS: [[number, number], [number, number]] = [
  [1.5, 3.0],
  [16.0, 15.3],
];

type Props = { point: Point | null; onPick: (latitude: number, longitude: number) => void; styleUrl: string };

/**
 * A MapLibre map that reports where the user clicks and shows the chosen point. The library is
 * loaded in the browser only (it needs WebGL). Everything it does is also possible by typing
 * coordinates, so a failed basemap never blocks scoring.
 */
export function LocationMap({ point, onPick, styleUrl }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<MapLibreMap | null>(null);
  const marker = useRef<Marker | null>(null);
  const lib = useRef<typeof import("maplibre-gl") | null>(null);
  const pick = useRef(onPick);
  const latest = useRef(point);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    pick.current = onPick;
  }, [onPick]);

  function syncMarker() {
    const target = latest.current;
    if (!map.current || !lib.current) return;
    if (!target) {
      marker.current?.remove();
      marker.current = null;
      return;
    }
    const lngLat: [number, number] = [target.longitude, target.latitude];
    if (marker.current) {
      marker.current.setLngLat(lngLat);
      return;
    }
    const color = getComputedStyle(document.documentElement).getPropertyValue("--tt-forest").trim() || "#1f4d3a";
    marker.current = new lib.current.Marker({ color }).setLngLat(lngLat).addTo(map.current);
  }

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      const maplibre = await import("maplibre-gl");
      if (cancelled || !container.current) return;
      lib.current = maplibre;
      // The worker is a static file (scripts/copy-maplibre-worker.mjs): bundlers do not emit it.
      maplibre.setWorkerUrl("/maplibre-gl-worker.mjs");
      const instance = new maplibre.Map({
        container: container.current,
        style: styleUrl,
        // Open on the whole country at any screen size (a fixed zoom cut off the north and south on phones).
        bounds: NIGERIA,
        fitBoundsOptions: { padding: 16 },
        maxBounds: BOUNDS,
        attributionControl: { compact: true },
      });
      instance.addControl(new maplibre.NavigationControl({ showCompass: false }), "top-right");
      instance.on("click", (e) => pick.current(e.lngLat.lat, e.lngLat.lng));
      instance.on("error", () => {
        if (!instance.isStyleLoaded()) setFailed(true);
      });
      instance.on("load", () => {
        setFailed(false);
        // MapLibre opens the compact attribution at start; on a small map it covers the bottom. The (i) button still opens it.
        container.current?.querySelector(".maplibregl-ctrl-attrib.maplibregl-compact-show")?.classList.remove("maplibregl-compact-show");
        syncMarker();
      });
      map.current = instance;
    })();
    return () => {
      cancelled = true;
      marker.current?.remove();
      marker.current = null;
      map.current?.remove();
      map.current = null;
    };
  }, [styleUrl]);

  useEffect(() => {
    latest.current = point;
    syncMarker();
    if (point && map.current) {
      map.current.easeTo({ center: [point.longitude, point.latitude], duration: 400 });
    }
  }, [point]);

  return (
    // MapLibre's stylesheet makes its container `position: relative`, so the container needs a
    // real height (size-full) and cannot be absolutely positioned.
    <div className="relative size-full min-h-80 overflow-hidden rounded-lg border border-border bg-muted">
      <div ref={container} className="size-full" role="application" aria-label="Map of Nigeria: click a place to score it" />
      {failed ? (
        <div className="absolute inset-x-4 top-4 flex items-start gap-2 rounded-md border border-border bg-card p-3 text-xs text-muted-foreground shadow-card">
          <MapPinOff aria-hidden className="mt-0.5 size-4 shrink-0" />
          <span>The map could not load. You can still score a place by typing its coordinates.</span>
        </div>
      ) : null}
    </div>
  );
}
