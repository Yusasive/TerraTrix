import type { NextConfig } from "next";

const config: NextConfig = {
  // Standalone output keeps the ECS image small (ARCHITECTURE §19).
  output: "standalone",
  poweredByHeader: false,
  typedRoutes: true,
};

export default config;
