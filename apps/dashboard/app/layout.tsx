import type { Metadata, Viewport } from "next";
import { Inter, Source_Sans_3 } from "next/font/google";
import type { ReactNode } from "react";

import "./globals.css";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });
const sourceSans = Source_Sans_3({ subsets: ["latin"], variable: "--font-source-sans", display: "swap" });

export const metadata: Metadata = {
  title: { default: "TerraTrix", template: "%s · TerraTrix" },
  description: "Location-level climate risk intelligence for agricultural lending in Nigeria.",
};

export const viewport: Viewport = { themeColor: "#10382c" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en-NG" className={`${inter.variable} ${sourceSans.variable}`}>
      <body>{children}</body>
    </html>
  );
}
