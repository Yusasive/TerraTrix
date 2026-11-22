import Link from "next/link";

import { LogoMark } from "@/components/brand/logo";
import { Badge } from "@/components/ui/badge";
import { UserMenu } from "@/components/shell/user-menu";
import { SearchBox } from "@/components/shell/search-box";
import type { Me } from "@/lib/auth/session";

export function Topbar({ envLabel, me }: { envLabel: string; me: Me }) {
  return (
    <header className="sticky top-0 z-30 border-b border-border bg-background/80 backdrop-blur-md">
      <div className="flex h-16 items-center gap-4 px-4 sm:px-6 lg:px-8">
        <Link href="/overview" className="lg:hidden" aria-label="TerraTrix home">
          <LogoMark />
        </Link>
        <SearchBox />
        <div className="ml-auto flex items-center gap-3">
          <Badge tone="warning" className="hidden sm:inline-flex">
            <span aria-hidden className="size-1.5 rounded-full bg-current" />
            {envLabel}
          </Badge>
          <UserMenu me={me} />
        </div>
      </div>
    </header>
  );
}
