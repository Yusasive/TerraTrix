import { cn } from "@/lib/utils";

/*
 * Approximation of the TerraTrix "T" mark from the brand guide.
 * TODO: replace with the official vector logo once design exports it (SVG).
 */
export function LogoMark({ tone = "brand", className }: { tone?: "brand" | "inverse"; className?: string }) {
  const body = tone === "brand" ? "var(--tt-forest)" : "#ffffff";
  const vein = "var(--tt-sage)";
  return (
    <svg viewBox="0 0 40 40" aria-hidden className={cn("size-8 shrink-0", className)}>
      <path
        fill={body}
        d="M4.5 10C4.5 6.7 7.2 5 11 5h20.5c3.6 0 4.8 4 1.8 5.8C30.1 12.6 26 13.3 21 13.3H9.3c-2.8 0-4.8-1.3-4.8-3.3Z"
      />
      <path
        fill={body}
        d="M16.6 13.3h8.2v11.4c0 5.4 2.1 8.9 6.2 10.5-1.1.9-3.1 1.6-5.2 1.6-5.6 0-9.2-4-9.2-10.4V13.3Z"
      />
      <path d="M9 9.6c4.5-1.7 11-2.1 19.5-1.7" fill="none" stroke={vein} strokeWidth="1.5" strokeLinecap="round" />
      <path d="M20.7 16v9.2c0 3.6 1.2 6.4 3.6 8.3" fill="none" stroke={vein} strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

export function Logo({
  tone = "brand",
  tagline = false,
  className,
}: {
  tone?: "brand" | "inverse";
  tagline?: boolean;
  className?: string;
}) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <LogoMark tone={tone} />
      <span className="flex flex-col leading-none">
        <span className={cn("text-lg font-semibold tracking-tight", tone === "brand" ? "text-forest" : "text-white")}>
          TerraTrix
        </span>
        {tagline ? (
          <span className={cn("mt-1 text-[11px] whitespace-nowrap", tone === "brand" ? "text-muted-foreground" : "text-sage")}>
            Climate Risk Intelligence
          </span>
        ) : null}
      </span>
    </span>
  );
}
