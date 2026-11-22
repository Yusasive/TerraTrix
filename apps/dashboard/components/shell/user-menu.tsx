import { ChevronDown, Code, LogOut, Settings } from "lucide-react";
import Link from "next/link";

import { logout } from "@/app/(auth)/actions";
import { DismissibleDetails } from "@/components/shell/dismissible-details";
import type { Me } from "@/lib/auth/session";

const ROLE_LABELS: Record<string, string> = {
  owner: "Owner",
  admin: "Admin",
  risk_manager: "Risk manager",
  credit_officer: "Credit officer",
  developer: "Developer",
  viewer: "Viewer",
};

function initials(name: string) {
  const parts = name.trim().split(/\s+/);
  return ((parts[0]?.[0] ?? "") + (parts.length > 1 ? (parts.at(-1)?.[0] ?? "") : "")).toUpperCase();
}

const itemClass =
  "flex w-full items-center gap-2.5 rounded-md px-2 py-2 text-left text-sm transition-colors hover:bg-accent focus-visible:outline-offset-0";

/** Account menu. Opens without client JavaScript; the wrapper adds outside-click and Escape to close. */
export function UserMenu({ me }: { me: Me }) {
  return (
    <DismissibleDetails
      className="group relative"
      summaryClassName="flex cursor-pointer list-none items-center gap-2 rounded-lg p-1 pr-2 transition-colors hover:bg-accent group-open:bg-accent [&::-webkit-details-marker]:hidden"
      summary={
        <>
          <span className="flex size-8 items-center justify-center rounded-full bg-forest text-xs font-semibold text-white">
            {initials(me.user.name)}
          </span>
          <span className="hidden max-w-40 flex-col text-left leading-tight md:flex">
            <span className="truncate text-sm font-medium">{me.user.name}</span>
            <span className="truncate text-xs text-muted-foreground">{me.organization.organization_name}</span>
          </span>
          <ChevronDown aria-hidden className="hidden size-4 text-muted-foreground transition-transform group-open:rotate-180 md:block" />
          <span className="sr-only">Account menu</span>
        </>
      }
    >
      <div className="absolute right-0 z-40 mt-2 w-64 rounded-xl border border-border bg-popover p-1.5 shadow-card">
        <div className="px-2 py-2">
          <p className="truncate text-sm font-semibold">{me.user.name}</p>
          <p className="truncate text-xs text-muted-foreground">{me.user.email}</p>
          <p className="mt-2 text-xs text-muted-foreground">
            {me.organization.organization_name} · {ROLE_LABELS[me.organization.role] ?? me.organization.role}
          </p>
        </div>
        <div className="my-1 border-t border-border" />
        <Link href="/settings" className={itemClass}>
          <Settings aria-hidden className="size-4 text-muted-foreground" />
          Settings
        </Link>
        <Link href="/developers" className={itemClass}>
          <Code aria-hidden className="size-4 text-muted-foreground" />
          API keys
        </Link>
        <div className="my-1 border-t border-border" />
        <form action={logout}>
          <button type="submit" className={itemClass}>
            <LogOut aria-hidden className="size-4 text-muted-foreground" />
            Sign out
          </button>
        </form>
      </div>
    </DismissibleDetails>
  );
}
