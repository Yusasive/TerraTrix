import { ShieldCheck } from "lucide-react";
import type { Metadata } from "next";

import { ComingSoon } from "@/components/shell/coming-soon";

export const metadata: Metadata = { title: "Policy rules" };

export default function Page() {
  return (
    <ComingSoon title="Policy rules" description="Turn risk scores into lending decisions your team agrees on." icon={ShieldCheck} emptyTitle="Default rules apply">
      You will be able to edit the rules that map bands and scores to decisions, with full version history.
    </ComingSoon>
  );
}
