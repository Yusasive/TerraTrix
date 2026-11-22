import {
  ChartColumn,
  Code,
  FileText,
  Gauge,
  LayoutDashboard,
  Layers,
  MapPin,
  Settings,
  ShieldCheck,
  type LucideIcon,
} from "lucide-react";
import type { Route } from "next";

export type NavItem = { href: Route; label: string; icon: LucideIcon };

// Information architecture from the brand guide's "Brand in action" panel (ARCHITECTURE §14.6).
export const PRIMARY_NAV: NavItem[] = [
  { href: "/overview", label: "Overview", icon: LayoutDashboard },
  { href: "/explorer", label: "Risk explorer", icon: MapPin },
  { href: "/reports", label: "Reports", icon: FileText },
  { href: "/portfolio", label: "Portfolio", icon: ChartColumn },
  { href: "/batch", label: "Batch analysis", icon: Layers },
  { href: "/policy", label: "Policy rules", icon: ShieldCheck },
];

export const SECONDARY_NAV: NavItem[] = [
  { href: "/developers", label: "Developers", icon: Code },
  { href: "/usage", label: "Usage", icon: Gauge },
  { href: "/settings", label: "Settings", icon: Settings },
];

/** Sidebar sections. */
export const NAV_GROUPS: { label: string; items: NavItem[] }[] = [
  { label: "Workspace", items: PRIMARY_NAV },
  { label: "Build and manage", items: SECONDARY_NAV },
];

/** Phone bottom bar (ADR 017); everything else sits behind "More". */
export const MOBILE_TABS: NavItem[] = [
  { href: "/overview", label: "Home", icon: LayoutDashboard },
  { href: "/reports", label: "Reports", icon: FileText },
  { href: "/explorer", label: "Explorer", icon: MapPin },
];

export function isActive(pathname: string, href: string) {
  return pathname === href || pathname.startsWith(`${href}/`);
}
