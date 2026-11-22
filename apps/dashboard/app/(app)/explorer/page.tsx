import type { Metadata } from "next";

import { Explorer } from "@/components/explorer/explorer";
import { PageHeader } from "@/components/shell/page-header";
import { requireUser } from "@/lib/auth/session";

export const metadata: Metadata = { title: "Risk explorer" };

// Read at request time (not build time), so the basemap can change without a rebuild.
const DEFAULT_STYLE = "https://tiles.openfreemap.org/styles/liberty";

const first = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v)?.trim();

export default async function ExplorerPage({
  searchParams,
}: {
  searchParams: Promise<{ lat?: string | string[]; lng?: string | string[] }>;
}) {
  await requireUser();
  const { lat, lng } = await searchParams;
  const latitude = first(lat);
  const longitude = first(lng);
  return (
    <>
      <PageHeader
        title="Risk explorer"
        description="Click the map or enter coordinates to score a location for a crop."
      />
      <Explorer
        styleUrl={process.env.TT_MAP_STYLE_URL || DEFAULT_STYLE}
        initial={latitude && longitude ? { latitude, longitude } : undefined}
      />
    </>
  );
}
