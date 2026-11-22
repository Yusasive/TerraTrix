import type { CSSProperties } from "react";

// Brand colours from the brand guide, as plain hex because image rendering has no access to CSS variables.
export const BRAND = { forest: "#174D3A", pine: "#10382C", sage: "#A8C4AF", ivory: "#F7F8F5", gold: "#D9AE55" };

export const SITE_NAME = "TerraTrix";
export const SITE_TAGLINE = "Climate Risk Intelligence";
export const SITE_DESCRIPTION =
  "Flood, drought and heat risk for any farm in Nigeria. Enter a location and a crop to get a risk score, a confidence level and a suggested next step for agricultural lending and insurance, built from open satellite and climate data.";

/** The "T" mark (same paths as components/brand/logo.tsx) for use inside generated images. */
export function MarkSvg({ size, body = BRAND.ivory, vein = BRAND.sage }: { size: number; body?: string; vein?: string }) {
  const style: CSSProperties = { display: "flex" };
  return (
    <svg width={size} height={size} viewBox="0 0 40 40" style={style}>
      <path fill={body} d="M4.5 10C4.5 6.7 7.2 5 11 5h20.5c3.6 0 4.8 4 1.8 5.8C30.1 12.6 26 13.3 21 13.3H9.3c-2.8 0-4.8-1.3-4.8-3.3Z" />
      <path fill={body} d="M16.6 13.3h8.2v11.4c0 5.4 2.1 8.9 6.2 10.5-1.1.9-3.1 1.6-5.2 1.6-5.6 0-9.2-4-9.2-10.4V13.3Z" />
      <path d="M9 9.6c4.5-1.7 11-2.1 19.5-1.7" fill="none" stroke={vein} strokeWidth="1.5" strokeLinecap="round" />
      <path d="M20.7 16v9.2c0 3.6 1.2 6.4 3.6 8.3" fill="none" stroke={vein} strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}
