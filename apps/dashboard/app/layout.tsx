import type { Metadata, Viewport } from "next";
import { Inter } from "next/font/google";
import type { ReactNode } from "react";

import "./globals.css";

// One typeface for the whole product. `opsz` lets Inter draw tighter, sharper letters at large sizes.
const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap", axes: ["opsz"] });

export const metadata: Metadata = {
  title: { default: "TerraTrix", template: "%s · TerraTrix" },
  description: "Location-level climate risk intelligence for agricultural lending in Nigeria.",
};

export const viewport: Viewport = { themeColor: "#10382c" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en-NG" className={inter.variable}>
      <body>{children}</body>
    </html>
  );
}
