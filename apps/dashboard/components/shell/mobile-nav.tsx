"use client";

import { Ellipsis, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

import { isActive, MOBILE_TABS, PRIMARY_NAV, SECONDARY_NAV } from "@/components/shell/nav-items";
import { cn } from "@/lib/utils";

const tabClass = "flex flex-1 flex-col items-center gap-1 py-2 text-[11px] font-medium";

export function MobileNav() {
  const pathname = usePathname();
  // Remember where the sheet was opened so navigating away closes it without an effect.
  const [openedOn, setOpenedOn] = useState<string | null>(null);
  const open = openedOn === pathname;
  const setOpen = (next: boolean) => setOpenedOn(next ? pathname : null);
  const inTabs = MOBILE_TABS.some((t) => isActive(pathname, t.href));

  return (
    <>
      {open ? (
        <div className="fixed inset-0 z-40 bg-ink/40 lg:hidden" onClick={() => setOpen(false)}>
          <nav
            id="more-nav"
            aria-label="All pages"
            className="absolute inset-x-0 bottom-0 rounded-t-xl bg-card px-3 pt-3 pb-[calc(env(safe-area-inset-bottom)+5rem)]"
            onClick={(e) => e.stopPropagation()}
          >
            <ul className="grid grid-cols-1 gap-1">
              {[...PRIMARY_NAV, ...SECONDARY_NAV].map(({ href, label, icon: Icon }) => (
                <li key={href}>
                  <Link
                    href={href}
                    aria-current={isActive(pathname, href) ? "page" : undefined}
                    onClick={() => setOpen(false)}
                    className={cn(
                      "flex items-center gap-3 rounded-md px-3 py-3 text-sm",
                      isActive(pathname, href) ? "bg-muted font-medium text-forest" : "hover:bg-muted",
                    )}
                  >
                    <Icon aria-hidden className="size-4 text-forest" />
                    {label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        </div>
      ) : null}

      <nav
        aria-label="Main"
        className="fixed inset-x-0 bottom-0 z-50 flex border-t border-border bg-card pb-[env(safe-area-inset-bottom)] lg:hidden"
      >
        {MOBILE_TABS.map(({ href, label, icon: Icon }) => {
          const active = isActive(pathname, href);
          return (
            <Link
              key={href}
              href={href}
              aria-current={active ? "page" : undefined}
              className={cn(tabClass, active ? "text-forest" : "text-muted-foreground")}
            >
              <Icon aria-hidden className="size-5" />
              {label}
            </Link>
          );
        })}
        <button
          type="button"
          aria-expanded={open}
          aria-controls="more-nav"
          onClick={() => setOpen(!open)}
          className={cn(tabClass, open || !inTabs ? "text-forest" : "text-muted-foreground")}
        >
          {open ? <X aria-hidden className="size-5" /> : <Ellipsis aria-hidden className="size-5" />}
          More
        </button>
      </nav>
    </>
  );
}
