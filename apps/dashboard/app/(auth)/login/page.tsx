import type { Metadata } from "next";

import { LoginForm } from "@/components/auth/forms";

export const metadata: Metadata = { title: "Sign in" };

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string; reset?: string }>;
}) {
  const { next, reset } = await searchParams;
  return (
    <LoginForm next={next} notice={reset ? "Password changed. Sign in with your new password." : undefined} />
  );
}
