"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { Logo } from "@/components/brand/logo";
import { isActive, NAV_GROUPS, type NavItem } from "@/components/shell/nav-items";
import { cn } from "@/lib/utils";

function SidebarLink({ item, pathname }: { item: NavItem; pathname: string }) {
  const active = isActive(pathname, item.href);
  const Icon = item.icon;
  return (
    <Link
      href={item.href}
      aria-current={active ? "page" : undefined}
      className={cn(
        "group relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors focus-visible:outline-gold",
        active ? "bg-white/10 text-white" : "text-sage hover:bg-white/5 hover:text-white",
      )}
    >
      {/* Gold marker on the current page: a second cue besides colour. */}
      <span
        aria-hidden
        className={cn(
          "absolute top-1/2 left-0 h-5 w-[3px] -translate-y-1/2 rounded-r-full bg-gold transition-opacity",
          active ? "opacity-100" : "opacity-0",
        )}
      />
      <Icon aria-hidden className={cn("size-[18px] shrink-0 transition-colors", active ? "text-gold" : "group-hover:text-white")} />
      {item.label}
    </Link>
  );
}

export function Sidebar({ footer }: { footer?: ReactNode }) {
  const pathname = usePathname();
  return (
    <aside className="sticky top-0 hidden h-dvh w-64 shrink-0 flex-col bg-pine px-3 py-5 lg:flex">
      <Link href="/overview" className="rounded-lg px-3 py-1 focus-visible:outline-gold" aria-label="TerraTrix overview">
        <Logo tone="inverse" tagline />
      </Link>
      <nav aria-label="Main" className="mt-8 flex flex-1 flex-col gap-6 overflow-y-auto">
        {NAV_GROUPS.map((group) => (
          <div key={group.label}>
            <h2 className="px-3 pb-2 text-[11px] font-semibold tracking-wider text-sage/60 uppercase">{group.label}</h2>
            <div className="flex flex-col gap-0.5">
              {group.items.map((item) => (
                <SidebarLink key={item.href} item={item} pathname={pathname} />
              ))}
            </div>
          </div>
        ))}
      </nav>
      {footer ? <div className="mt-4 rounded-lg bg-white/5 px-3 py-3 ring-1 ring-white/10">{footer}</div> : null}
    </aside>
  );
}
