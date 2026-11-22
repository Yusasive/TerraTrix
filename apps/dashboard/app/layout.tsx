import type { Metadata, Viewport } from "next";
import { Fira_Sans } from "next/font/google";
import type { ReactNode } from "react";

import { SITE_DESCRIPTION, SITE_NAME, SITE_TAGLINE } from "@/lib/brand-image";

import "./globals.css";

// One typeface for the whole product. Fira Sans is a static font family, so only the weights the UI uses are loaded.
const firaSans = Fira_Sans({ subsets: ["latin"], weight: ["400", "500", "600", "700"], variable: "--font-fira-sans", display: "swap" });

const siteUrl = process.env.TT_SITE_URL ?? process.env.RENDER_EXTERNAL_URL ?? "http://localhost:3000";

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl),
  title: { default: `${SITE_NAME}: ${SITE_TAGLINE}`, template: `%s · ${SITE_NAME}` },
  description: SITE_DESCRIPTION,
  applicationName: SITE_NAME,
  keywords: ["climate risk", "agricultural lending", "flood risk", "drought risk", "heat stress", "Nigeria", "agri-insurance"],
  openGraph: {
    type: "website",
    siteName: SITE_NAME,
    locale: "en_NG",
    title: `${SITE_NAME}: ${SITE_TAGLINE}`,
    description: SITE_DESCRIPTION,
  },
  twitter: { card: "summary_large_image", title: `${SITE_NAME}: ${SITE_TAGLINE}`, description: SITE_DESCRIPTION },
};

export const viewport: Viewport = { themeColor: "#10382c" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en-NG" className={firaSans.variable}>
      <body>{children}</body>
    </html>
  );
}
