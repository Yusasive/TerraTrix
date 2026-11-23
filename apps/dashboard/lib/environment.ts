import "server-only";

export type EnvironmentBadge = { label: string; tone: "warning" | "info" } | null;

/**
 * Which environment this dashboard runs in, for the top-bar badge. Read at request time from
 * TT_ENV (the same names as the API: local, test, staging, production). Without TT_ENV, a
 * development server is "local" and a production build shows nothing, so a deploy that forgot
 * the variable never claims to be local.
 */
export function environmentBadge(): EnvironmentBadge {
  const env = (process.env.TT_ENV ?? (process.env.NODE_ENV === "production" ? "production" : "local")).toLowerCase();
  switch (env) {
    case "local":
      return { label: "Local", tone: "warning" };
    case "test":
      return { label: "Test", tone: "warning" };
    case "staging":
      return { label: "Staging", tone: "info" };
    default:
      return null; // production: no badge
  }
}
