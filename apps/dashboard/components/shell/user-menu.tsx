import { ChevronDown, LogOut } from "lucide-react";

import { logout } from "@/app/(auth)/actions";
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

/** Account menu. A <details> element, so it opens without client JavaScript. */
export function UserMenu({ me }: { me: Me }) {
  return (
    <details className="group relative">
      <summary className="flex cursor-pointer list-none items-center gap-2 rounded-md p-1 hover:bg-accent [&::-webkit-details-marker]:hidden">
        <span className="flex size-8 items-center justify-center rounded-full bg-forest text-xs font-semibold text-white">
          {initials(me.user.name)}
        </span>
        <span className="hidden flex-col text-left leading-tight sm:flex">
          <span className="text-sm font-medium">{me.user.name}</span>
          <span className="text-xs text-muted-foreground">{me.organization.organization_name}</span>
        </span>
        <ChevronDown aria-hidden className="hidden size-4 text-muted-foreground transition-transform group-open:rotate-180 sm:block" />
        <span className="sr-only">Account menu</span>
      </summary>
      <div className="absolute right-0 z-40 mt-2 w-64 rounded-lg border border-border bg-popover p-2 shadow-card">
        <div className="px-2 py-2">
          <p className="truncate text-sm font-medium">{me.user.name}</p>
          <p className="truncate text-xs text-muted-foreground">{me.user.email}</p>
          <p className="mt-2 text-xs text-muted-foreground">
            {me.organization.organization_name} · {ROLE_LABELS[me.organization.role] ?? me.organization.role}
          </p>
        </div>
        <div className="my-1 border-t border-border" />
        <form action={logout}>
          <button
            type="submit"
            className="flex w-full items-center gap-2 rounded-md px-2 py-2 text-left text-sm hover:bg-accent"
          >
            <LogOut aria-hidden className="size-4" />
            Sign out
          </button>
        </form>
      </div>
    </details>
  );
}
