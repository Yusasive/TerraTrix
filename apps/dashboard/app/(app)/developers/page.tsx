import { Code } from "lucide-react";
import type { Metadata } from "next";

import { ComingSoon } from "@/components/shell/coming-soon";

export const metadata: Metadata = { title: "Developers" };

export default function Page() {
  return (
    <ComingSoon title="Developers" description="API keys, webhooks and documentation." icon={Code} emptyTitle="No API keys yet">
      Create test and live keys, register webhooks and find the API docs here.
    </ComingSoon>
  );
}
