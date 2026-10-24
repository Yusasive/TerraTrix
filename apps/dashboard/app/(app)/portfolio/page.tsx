import { ChartColumn } from "lucide-react";
import type { Metadata } from "next";

import { ComingSoon } from "@/components/shell/coming-soon";

export const metadata: Metadata = { title: "Portfolio" };

export default function Page() {
  return (
    <ComingSoon title="Portfolio" description="Where your exposure sits, by area and risk band." icon={ChartColumn} emptyTitle="No portfolio data yet">
      Once reports exist you can see them grouped by area and band, filter them and export.
    </ComingSoon>
  );
}
