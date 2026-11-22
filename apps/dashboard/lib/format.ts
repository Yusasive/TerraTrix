const lagos = { timeZone: "Africa/Lagos" } as const;

export const formatDateTime = (iso: string): string =>
  new Intl.DateTimeFormat("en-NG", { dateStyle: "medium", timeStyle: "short", ...lagos }).format(new Date(iso));

export const formatDate = (iso: string): string =>
  new Intl.DateTimeFormat("en-NG", { dateStyle: "medium", timeZone: "UTC" }).format(new Date(iso));

/** "Kano · Kano Municipal" */
export const placeName = (state: string, lga: string): string => `${state} · ${lga}`;

export const HAZARD_LABELS = { flood: "Flood", drought: "Drought", heat: "Heat stress" } as const;
export const CONFIDENCE_LABELS = { LOW: "Low", MEDIUM: "Medium", HIGH: "High" } as const;

const BUCKETS: Record<string, string> = {
  EARLY: "Early planting",
  MAIN: "Main season",
  LATE: "Late planting",
  SECOND: "Second season",
};
export const bucketLabel = (bucket: string): string => BUCKETS[bucket] ?? bucket;

/** "DERIVED_SAVANNA" -> "Derived savanna" */
export const zoneLabel = (zone: string): string => {
  const text = zone.replaceAll("_", " ").toLowerCase();
  return text.charAt(0).toUpperCase() + text.slice(1);
};
