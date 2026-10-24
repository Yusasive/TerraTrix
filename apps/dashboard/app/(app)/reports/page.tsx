import { FileText } from "lucide-react";
import type { Metadata } from "next";

import { ComingSoon } from "@/components/shell/coming-soon";

export const metadata: Metadata = { title: "Reports" };

export default function Page() {
  return (
    <ComingSoon title="Reports" description="Every risk report your organisation has generated." icon={FileText} emptyTitle="No reports yet">
      Reports from the API, the explorer and batch jobs will be listed here, with PDF downloads.
    </ComingSoon>
  );
}
