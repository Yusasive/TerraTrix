import { Gauge } from "lucide-react";
import type { Metadata } from "next";

import { ComingSoon } from "@/components/shell/coming-soon";

export const metadata: Metadata = { title: "Usage" };

export default function Page() {
  return (
    <ComingSoon title="Usage" description="API calls and reports against your plan." icon={Gauge} emptyTitle="No usage yet">
      Monthly report counts and quota will show here.
    </ComingSoon>
  );
}
