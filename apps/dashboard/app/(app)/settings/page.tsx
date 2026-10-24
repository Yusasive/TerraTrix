import { Settings } from "lucide-react";
import type { Metadata } from "next";

import { ComingSoon } from "@/components/shell/coming-soon";

export const metadata: Metadata = { title: "Settings" };

export default function Page() {
  return (
    <ComingSoon title="Settings" description="Profile, members, security and compliance." icon={Settings} emptyTitle="Settings arrive with sign-in">
      Profile, team members, two-factor authentication and data retention settings will live here.
    </ComingSoon>
  );
}
