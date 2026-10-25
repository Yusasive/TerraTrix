"use client";

import { MailCheck } from "lucide-react";
import Link from "next/link";
import { useActionState } from "react";

import {
  type FormState,
  login,
  requestPasswordReset,
  resetPassword,
  signup,
  verifyEmail,
} from "@/app/(auth)/actions";
import { AuthHeading, Field, FormAlert, SubmitButton } from "@/components/auth/fields";
import { Button } from "@/components/ui/button";

const empty: FormState = {};

const ORG_TYPES = [
  ["mfb", "Microfinance bank"],
  ["commercial_bank", "Commercial bank"],
  ["insurer", "Insurer"],
  ["dfi", "Development finance institution"],
  ["aggregator", "Agri-business or aggregator"],
  ["other", "Other"],
] as const;

export function LoginForm({ next, notice }: { next?: string; notice?: string }) {
  const [state, action] = useActionState(login, empty);
  return (
    <>
      <AuthHeading title="Sign in">Welcome back to TerraTrix.</AuthHeading>
      <form action={action} className="flex flex-col gap-4" noValidate>
        {notice && !state.error ? <FormAlert tone="success">{notice}</FormAlert> : null}
        {state.error ? <FormAlert tone="error">{state.error}</FormAlert> : null}
        <input type="hidden" name="next" value={next ?? ""} />
        <Field
          label="Work email"
          name="email"
          type="email"
          autoComplete="email"
          required
          defaultValue={state.values?.email}
          error={state.fieldErrors?.email}
        />
        <Field
          label="Password"
          name="password"
          type="password"
          autoComplete="current-password"
          required
          error={state.fieldErrors?.password}
        />
        <div className="-mt-2 text-right">
          <Link href="/forgot-password" className="text-sm text-forest underline-offset-4 hover:underline">
            Forgot password?
          </Link>
        </div>
        <SubmitButton pendingText="Signing in…">Sign in</SubmitButton>
      </form>
      <p className="mt-6 text-center text-sm text-muted-foreground">
        New to TerraTrix?{" "}
        <Link href="/signup" className="font-medium text-forest underline-offset-4 hover:underline">
          Create an account
        </Link>
      </p>
    </>
  );
}

export function SignupForm() {
  const [state, action] = useActionState(signup, empty);
  if (state.ok) {
    return (
      <div className="flex flex-col items-start gap-4">
        <span className="flex size-11 items-center justify-center rounded-full bg-risk-low-bg text-risk-low-fg">
          <MailCheck aria-hidden className="size-5" />
        </span>
        <AuthHeading title="Check your email">
          We sent a confirmation link to {state.message}. Open it to finish setting up your account.
        </AuthHeading>
        <p className="text-sm text-muted-foreground">
          No email after a few minutes? Check spam, or{" "}
          <Link href="/signup" className="text-forest underline-offset-4 hover:underline">
            sign up again
          </Link>{" "}
          to resend it.
        </p>
      </div>
    );
  }
  const v = state.values ?? {};
  const e = state.fieldErrors ?? {};
  return (
    <>
      <AuthHeading title="Create your account">
        Set up TerraTrix for your organization. You will be its owner.
      </AuthHeading>
      <form action={action} className="flex flex-col gap-4" noValidate>
        {state.error ? <FormAlert tone="error">{state.error}</FormAlert> : null}
        <Field label="Your name" name="name" autoComplete="name" required defaultValue={v.name} error={e.name} />
        <Field
          label="Work email"
          name="email"
          type="email"
          autoComplete="email"
          required
          defaultValue={v.email}
          error={e.email}
        />
        <Field
          label="Organization"
          name="organization_name"
          autoComplete="organization"
          required
          defaultValue={v.organization_name}
          error={e.organization_name}
        />
        <div className="flex flex-col gap-1.5">
          <label htmlFor="organization_type" className="text-sm font-medium">
            Organization type
          </label>
          <select
            id="organization_type"
            name="organization_type"
            defaultValue={v.organization_type ?? "mfb"}
            className="h-10 rounded-md border border-input bg-card px-3 text-sm focus-visible:border-ring focus-visible:outline-none"
          >
            {ORG_TYPES.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <Field
          label="Password"
          name="password"
          type="password"
          autoComplete="new-password"
          required
          minLength={10}
          hint="At least 10 characters. A few unrelated words work well."
          error={e.password}
        />
        <SubmitButton pendingText="Creating account…">Create account</SubmitButton>
      </form>
      <p className="mt-6 text-center text-sm text-muted-foreground">
        Already have an account?{" "}
        <Link href="/login" className="font-medium text-forest underline-offset-4 hover:underline">
          Sign in
        </Link>
      </p>
    </>
  );
}

export function VerifyEmailForm({ token }: { token: string }) {
  const [state, action] = useActionState(verifyEmail, empty);
  if (state.ok) {
    return (
      <>
        <AuthHeading title="Email confirmed">Your account is ready. Sign in to continue.</AuthHeading>
        <Button asChild className="w-full">
          <Link href="/login">Sign in</Link>
        </Button>
      </>
    );
  }
  return (
    <>
      {/* A button, not an automatic confirmation: email scanners open links and would use up the token. */}
      <AuthHeading title="Confirm your email">Click below to confirm your email address.</AuthHeading>
      <form action={action} className="flex flex-col gap-4">
        {state.error ? <FormAlert tone="error">{state.error}</FormAlert> : null}
        <input type="hidden" name="token" value={token} />
        <SubmitButton pendingText="Confirming…">Confirm email</SubmitButton>
      </form>
    </>
  );
}

export function ForgotPasswordForm() {
  const [state, action] = useActionState(requestPasswordReset, empty);
  if (state.ok) {
    return (
      <AuthHeading title="Check your email">
        If an account exists for {state.values?.email}, we have sent a link to reset the password. It
        expires in 60 minutes.
      </AuthHeading>
    );
  }
  return (
    <>
      <AuthHeading title="Reset your password">
        Enter your work email and we will send you a reset link.
      </AuthHeading>
      <form action={action} className="flex flex-col gap-4" noValidate>
        {state.error ? <FormAlert tone="error">{state.error}</FormAlert> : null}
        <Field
          label="Work email"
          name="email"
          type="email"
          autoComplete="email"
          required
          defaultValue={state.values?.email}
          error={state.fieldErrors?.email}
        />
        <SubmitButton pendingText="Sending…">Send reset link</SubmitButton>
      </form>
      <p className="mt-6 text-center text-sm">
        <Link href="/login" className="text-forest underline-offset-4 hover:underline">
          Back to sign in
        </Link>
      </p>
    </>
  );
}

export function ResetPasswordForm({ token }: { token: string }) {
  const [state, action] = useActionState(resetPassword, empty);
  return (
    <>
      <AuthHeading title="Choose a new password">You will be signed out of other devices.</AuthHeading>
      <form action={action} className="flex flex-col gap-4" noValidate>
        {state.error ? <FormAlert tone="error">{state.error}</FormAlert> : null}
        <input type="hidden" name="token" value={token} />
        <Field
          label="New password"
          name="password"
          type="password"
          autoComplete="new-password"
          required
          minLength={10}
          hint="At least 10 characters."
          error={state.fieldErrors?.password}
        />
        <Field
          label="Confirm new password"
          name="confirm"
          type="password"
          autoComplete="new-password"
          required
          error={state.fieldErrors?.confirm}
        />
        <SubmitButton pendingText="Saving…">Save password</SubmitButton>
      </form>
    </>
  );
}
