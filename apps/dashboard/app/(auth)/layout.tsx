import type { ReactNode } from "react";

import { Logo } from "@/components/brand/logo";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-2">
      <aside className="relative hidden flex-col justify-between overflow-hidden bg-pine p-10 text-white lg:flex">
        <Logo tone="inverse" tagline />
        <div className="relative max-w-md">
          <p className="text-3xl leading-tight font-semibold">
            Understand risk.
            <br />
            Make informed decisions.
          </p>
          <div className="mt-4 h-0.5 w-12 bg-gold" />
          <p className="mt-4 font-prose text-sage">
            Location-level flood, drought and heat risk for agricultural lending across Nigeria.
          </p>
        </div>
        <p className="text-xs text-sage">© TerraTrix</p>
        {/* Topographic lines, purely decorative. */}
        <svg aria-hidden className="pointer-events-none absolute -right-24 -bottom-24 size-[28rem] text-white/5" viewBox="0 0 200 200">
          {[90, 75, 60, 45, 30].map((r) => (
            <circle key={r} cx="100" cy="100" r={r} fill="none" stroke="currentColor" strokeWidth="1.2" />
          ))}
        </svg>
      </aside>
      <main className="flex items-center justify-center px-4 py-10 sm:px-8">
        <div className="w-full max-w-sm">
          <div className="mb-8 lg:hidden">
            <Logo tagline />
          </div>
          {children}
        </div>
      </main>
    </div>
  );
}
