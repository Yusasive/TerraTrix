import type { Metadata } from "next";

import { ResetPasswordForm } from "@/components/auth/forms";
import { MissingToken } from "@/components/auth/missing-token";

export const metadata: Metadata = { title: "Choose a new password" };

export default async function ResetPasswordPage({ searchParams }: { searchParams: Promise<{ token?: string }> }) {
  const { token } = await searchParams;
  return token ? (
    <ResetPasswordForm token={token} />
  ) : (
    <MissingToken what="password reset" retryHref="/forgot-password" />
  );
}
