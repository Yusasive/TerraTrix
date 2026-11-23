import type { ReactNode } from "react";
import { Suspense } from "react";

import { ApiStatus } from "@/components/shell/api-status";
import { MobileNav } from "@/components/shell/mobile-nav";
import { Sidebar } from "@/components/shell/sidebar";
import { Topbar } from "@/components/shell/topbar";
import { requireUser } from "@/lib/auth/session";
import { environmentBadge } from "@/lib/environment";

// Every app page needs a session. proxy.ts redirects early, but the layout checks too:
// it must not rely on proxy alone (Next.js data-security guidance).
export default async function AppLayout({ children }: { children: ReactNode }) {
  const me = await requireUser();
  return (
    <div className="flex min-h-dvh">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-card focus:px-3 focus:py-2"
      >
        Skip to content
      </a>
      <Sidebar
        footer={
          <Suspense fallback={<p className="text-xs text-sage">Checking API…</p>}>
            <ApiStatus />
          </Suspense>
        }
      />
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar environment={environmentBadge()} me={me} />
        <main id="main" className="flex-1 px-4 pt-6 pb-24 sm:px-6 lg:px-8 lg:pb-10">
          <div className="mx-auto w-full max-w-6xl">{children}</div>
        </main>
      </div>
      <MobileNav />
    </div>
  );
}
