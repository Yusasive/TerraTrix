import { ImageResponse } from "next/og";

import { BRAND, MarkSvg } from "@/lib/brand-image";

export const size = { width: 180, height: 180 };
export const contentType = "image/png";

// iOS rounds the corners itself, so this is a full-bleed square.
export default function AppleIcon() {
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center", background: BRAND.forest }}>
        <MarkSvg size={124} />
      </div>
    ),
    size,
  );
}
