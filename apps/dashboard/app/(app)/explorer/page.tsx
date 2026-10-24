import { MapPin } from "lucide-react";
import type { Metadata } from "next";

import { ComingSoon } from "@/components/shell/coming-soon";

export const metadata: Metadata = { title: "Risk explorer" };

export default async function ExplorerPage({ searchParams }: { searchParams: Promise<{ q?: string | string[] }> }) {
  const { q } = await searchParams;
  const query = (Array.isArray(q) ? q[0] : q)?.trim();
  return (
    <ComingSoon
      title="Risk explorer"
      description="Click the map or enter coordinates to score a location for a crop."
      icon={MapPin}
      emptyTitle={query ? `Search for “${query}” is not available yet` : "The map is not available yet"}
    >
      Location search, the Nigeria map and click-to-score reports are being built next.
    </ComingSoon>
  );
}
