import { Search } from "lucide-react";
import Link from "next/link";

import { LogoMark } from "@/components/brand/logo";
import { Badge } from "@/components/ui/badge";
import { UserMenu } from "@/components/shell/user-menu";
import { Input } from "@/components/ui/input";
import type { Me } from "@/lib/auth/session";

export function Topbar({ envLabel, me }: { envLabel: string; me: Me }) {
  return (
    <header className="sticky top-0 z-30 border-b border-border bg-background/90 backdrop-blur">
      <div className="flex h-16 items-center gap-3 px-4 sm:px-6 lg:px-8">
        <Link href="/overview" className="lg:hidden" aria-label="TerraTrix home">
          <LogoMark />
        </Link>
        {/* Plain GET form: works without JS and lands on the explorer with the query. */}
        <form action="/explorer" role="search" className="relative flex-1 lg:max-w-md">
          <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
          <label htmlFor="global-search" className="sr-only">
            Search locations, coordinates or reports
          </label>
          <Input
            id="global-search"
            name="q"
            type="search"
            placeholder="Search locations, coordinates or reports"
            className="pl-9"
          />
        </form>
        <div className="ml-auto flex items-center gap-3">
          <Badge tone="warning" className="hidden sm:inline-flex">
            {envLabel}
          </Badge>
          <UserMenu me={me} />
        </div>
      </div>
    </header>
  );
}
