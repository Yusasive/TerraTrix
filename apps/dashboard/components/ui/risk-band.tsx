import { BAND_STYLES, type RiskBand } from "@/lib/risk";
import { cn } from "@/lib/utils";

export function RiskBandBadge({ band, className }: { band: RiskBand; className?: string }) {
  const { label, icon: Icon, chip } = BAND_STYLES[band];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium",
        chip,
        className,
      )}
    >
      <Icon aria-hidden className="size-3.5" />
      {label}
    </span>
  );
}
