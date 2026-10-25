import type { Metadata } from "next";

import { VerifyEmailForm } from "@/components/auth/forms";
import { MissingToken } from "@/components/auth/missing-token";

export const metadata: Metadata = { title: "Confirm email" };

export default async function VerifyEmailPage({ searchParams }: { searchParams: Promise<{ token?: string }> }) {
  const { token } = await searchParams;
  return token ? <VerifyEmailForm token={token} /> : <MissingToken what="confirmation" retryHref="/signup" />;
}
