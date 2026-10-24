import { Layers } from "lucide-react";
import type { Metadata } from "next";

import { ComingSoon } from "@/components/shell/coming-soon";

export const metadata: Metadata = { title: "Batch analysis" };

export default function Page() {
  return (
    <ComingSoon title="Batch analysis" description="Score many locations at once from a CSV or JSON file." icon={Layers} emptyTitle="No batch jobs yet">
      Upload a file of locations and crops; we score each row and you download the results.
    </ComingSoon>
  );
}
