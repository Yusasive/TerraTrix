import { CloudRain, Thermometer, Waves } from "lucide-react";
import type { ReactNode } from "react";

import { Logo } from "@/components/brand/logo";
import { wakeApi } from "@/lib/api/server";

// What the scores are made of, in words a lender recognises. Kept to things the product really does.
const POINTS = [
  { icon: Waves, title: "Flood", text: "Height above the nearest river, read at the exact plot." },
  { icon: CloudRain, title: "Drought", text: "Thirty seasons of satellite rainfall at every farm." },
  { icon: Thermometer, title: "Heat", text: "Damaging heat days during each crop's sensitive stage." },
] as const;

export default function AuthLayout({ children }: { children: ReactNode }) {
  // Wake a sleeping API while the person types (Render free plan).
  wakeApi();
  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <aside className="relative hidden flex-col justify-between overflow-hidden bg-pine bg-[radial-gradient(60rem_40rem_at_100%_100%,rgb(23_77_58/0.6),transparent_65%)] p-12 text-white lg:flex xl:p-16">
        <Logo tone="inverse" tagline />

        <div className="relative max-w-lg">
          <h2 className="text-[2.5rem] leading-[1.1] font-semibold tracking-tight">
            Understand risk.
            <br />
            Make informed decisions.
          </h2>
          <div className="mt-5 h-0.5 w-14 bg-gold" />
          <p className="mt-5 text-lg leading-relaxed text-sage">
            Location-level flood, drought and heat risk for agricultural lending across Nigeria.
          </p>
          <ul className="mt-10 flex flex-col gap-5">
            {POINTS.map(({ icon: Icon, title, text }) => (
              <li key={title} className="flex items-start gap-4">
                <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-white/10 text-gold ring-1 ring-white/15">
                  <Icon aria-hidden className="size-5" />
                </span>
                <span>
                  <span className="block font-medium">{title}</span>
                  <span className="block text-sm leading-relaxed text-sage">{text}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>

        <p className="relative text-xs text-sage">Decision support for lenders. © TerraTrix</p>

        {/* Topographic lines, purely decorative. */}
        <svg
          aria-hidden
          className="pointer-events-none absolute -right-28 -bottom-28 size-[34rem] text-white/[0.06]"
          viewBox="0 0 200 200"
        >
          {[92, 78, 64, 50, 36, 22].map((r) => (
            <circle key={r} cx="100" cy="100" r={r} fill="none" stroke="currentColor" strokeWidth="1.1" />
          ))}
        </svg>
      </aside>

      {/* Top-aligned on phones (the on-screen keyboard does not push the form away), centred beyond. */}
      <main className="flex flex-col items-center justify-start px-4 pt-10 pb-10 sm:justify-center sm:px-8">
        <div className="w-full max-w-[26rem]">
          <div className="mb-8 lg:hidden">
            <Logo tagline />
          </div>
          <div className="sm:rounded-2xl sm:border sm:border-border sm:bg-card sm:p-9 sm:shadow-card">{children}</div>
        </div>
      </main>
    </div>
  );
}
