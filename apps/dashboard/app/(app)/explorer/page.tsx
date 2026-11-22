import type { Metadata } from "next";

import { Explorer } from "@/components/explorer/explorer";
import { PageHeader } from "@/components/shell/page-header";
import { requireUser } from "@/lib/auth/session";
import { parseCoordinates } from "@/lib/coordinates";

export const metadata: Metadata = { title: "Risk explorer" };

// Read at request time (not build time), so the basemap can change without a rebuild.
const DEFAULT_STYLE = "https://tiles.openfreemap.org/styles/liberty";

const first = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v)?.trim();

export default async function ExplorerPage({
  searchParams,
}: {
  searchParams: Promise<{ lat?: string | string[]; lng?: string | string[]; q?: string | string[] }>;
}) {
  await requireUser();
  const { lat, lng, q } = await searchParams;
  // The top-bar search sends ?q=. Coordinates in it drop a pin; anything else gets a note in the explorer.
  const query = first(q)?.slice(0, 120);
  const fromQuery = query ? parseCoordinates(query) : null;
  const latitude = fromQuery ? String(fromQuery.latitude) : first(lat);
  const longitude = fromQuery ? String(fromQuery.longitude) : first(lng);
  return (
    <>
      <PageHeader
        title="Risk explorer"
        description="Score any farm location in Nigeria for flood, drought and heat risk."
      />
      <Explorer
        styleUrl={process.env.TT_MAP_STYLE_URL || DEFAULT_STYLE}
        initial={latitude && longitude ? { latitude, longitude } : undefined}
        query={query && !fromQuery ? query : undefined}
      />
    </>
  );
}
