import { ImageResponse } from "next/og";

import { BRAND, MarkSvg, SITE_NAME, SITE_TAGLINE } from "@/lib/brand-image";

export const alt = "TerraTrix: location-level climate risk intelligence for agricultural lending in Nigeria";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

const BANDS = [
  { label: "Low", color: "#23845B" },
  { label: "Moderate", color: "#D9A12E" },
  { label: "High", color: "#E77A32" },
  { label: "Extreme", color: "#C94444" },
];

export default function OpenGraphImage() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: "64px 72px",
          color: BRAND.ivory,
          background: `linear-gradient(135deg, ${BRAND.forest} 0%, ${BRAND.pine} 100%)`,
          fontFamily: "sans-serif",
        }}
      >
        <div style={{ display: "flex", alignItems: "center" }}>
          <MarkSvg size={84} />
          <div style={{ display: "flex", flexDirection: "column", marginLeft: 22 }}>
            <div style={{ fontSize: 52, fontWeight: 700, letterSpacing: -1 }}>{SITE_NAME}</div>
            <div style={{ fontSize: 24, color: BRAND.sage, marginTop: 2 }}>{SITE_TAGLINE}</div>
          </div>
        </div>

        <div style={{ display: "flex", flexDirection: "column" }}>
          <div style={{ fontSize: 76, fontWeight: 700, lineHeight: 1.05, letterSpacing: -2, display: "flex", flexDirection: "column" }}>
            <span>Understand risk.</span>
            <span style={{ color: BRAND.gold }}>Make informed decisions.</span>
          </div>
          <div style={{ fontSize: 30, color: BRAND.sage, marginTop: 28, display: "flex" }}>
            Flood, drought and heat risk for any farm in Nigeria.
          </div>
        </div>

        <div style={{ display: "flex", alignItems: "center" }}>
          {BANDS.map((b) => (
            <div key={b.label} style={{ display: "flex", alignItems: "center", marginRight: 36 }}>
              <div style={{ width: 18, height: 18, borderRadius: 9, background: b.color, marginRight: 10 }} />
              <div style={{ fontSize: 24, color: BRAND.ivory }}>{b.label}</div>
            </div>
          ))}
        </div>
      </div>
    ),
    size,
  );
}
