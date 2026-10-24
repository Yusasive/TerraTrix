"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { Logo } from "@/components/brand/logo";
import { isActive, PRIMARY_NAV, SECONDARY_NAV, type NavItem } from "@/components/shell/nav-items";
import { cn } from "@/lib/utils";

function SidebarLink({ item, pathname }: { item: NavItem; pathname: string }) {
  const active = isActive(pathname, item.href);
  const Icon = item.icon;
  return (
    <Link
      href={item.href}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors",
        active ? "bg-forest font-medium text-white" : "text-sage hover:bg-white/5 hover:text-white",
      )}
    >
      <Icon aria-hidden className="size-4 shrink-0" />
      {item.label}
    </Link>
  );
}

export function Sidebar({ footer }: { footer?: ReactNode }) {
  const pathname = usePathname();
  return (
    <aside className="sticky top-0 hidden h-dvh w-60 shrink-0 flex-col bg-pine px-3 py-5 lg:flex">
      <Link href="/overview" className="px-3">
        <Logo tone="inverse" />
      </Link>
      <nav aria-label="Main" className="mt-8 flex flex-1 flex-col gap-1">
        {PRIMARY_NAV.map((item) => (
          <SidebarLink key={item.href} item={item} pathname={pathname} />
        ))}
        <div className="my-3 border-t border-white/10" />
        {SECONDARY_NAV.map((item) => (
          <SidebarLink key={item.href} item={item} pathname={pathname} />
        ))}
      </nav>
      {footer ? <div className="px-3 pt-4">{footer}</div> : null}
    </aside>
  );
}
