// MapLibre runs its rendering in a web worker. Bundlers do not emit that file, so it is
// served as a static asset instead and the map is pointed at it (components/explorer/location-map.tsx).
// Copied from node_modules on every build, so it always matches the installed version.
import { copyFileSync, mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const dist = dirname(createRequire(join(root, "package.json")).resolve("maplibre-gl/package.json"));
mkdirSync(join(root, "public"), { recursive: true });
copyFileSync(join(dist, "dist", "maplibre-gl-worker.mjs"), join(root, "public", "maplibre-gl-worker.mjs"));
