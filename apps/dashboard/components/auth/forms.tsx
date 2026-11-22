"use client";

import { ArrowLeft, MailCheck } from "lucide-react";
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
import {
  AuthHeading,
  Field,
  FormAlert,
  PasswordField,
  SubmitButton,
  useFocusFirstError,
} from "@/components/auth/fields";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";

const empty: FormState = {};

const ORG_TYPES = [
  ["mfb", "Microfinance bank"],
  ["commercial_bank", "Commercial bank"],
  ["insurer", "Insurer"],
  ["dfi", "Development finance institution"],
  ["aggregator", "Agri-business or aggregator"],
  ["other", "Other"],
] as const;

const LINK = "font-medium text-forest underline-offset-4 hover:underline";

export function LoginForm({ next, notice }: { next?: string; notice?: string }) {
  const [state, action] = useActionState(login, empty);
  useFocusFirstError(state);
  return (
    <>
      <AuthHeading title="Welcome back">Sign in to your TerraTrix workspace.</AuthHeading>
      <form action={action} className="flex flex-col gap-5" noValidate>
        {notice && !state.error ? <FormAlert tone="success">{notice}</FormAlert> : null}
        {state.error ? <FormAlert tone="error">{state.error}</FormAlert> : null}
        <input type="hidden" name="next" value={next ?? ""} />
        <Field
          label="Work email"
          name="email"
          type="email"
          autoComplete="username"
          autoCapitalize="none"
          spellCheck={false}
          inputMode="email"
          placeholder="you@organization.com"
          required
          defaultValue={state.values?.email}
          error={state.fieldErrors?.email}
        />
        <PasswordField
          autoComplete="current-password"
          required
          error={state.fieldErrors?.password}
          labelAction={
            <Link href="/forgot-password" className="text-sm text-forest underline-offset-4 hover:underline">
              Forgot password?
            </Link>
          }
        />
        <SubmitButton pendingText="Signing in…">Sign in</SubmitButton>
      </form>
      <p className="mt-7 text-center text-sm text-muted-foreground">
        New to TerraTrix?{" "}
        <Link href="/signup" className={LINK}>
          Create an account
        </Link>
      </p>
    </>
  );
}

export function SignupForm() {
  const [state, action] = useActionState(signup, empty);
  useFocusFirstError(state);
  if (state.ok) {
    return (
      <div className="flex flex-col items-start gap-5">
        <span className="flex size-12 items-center justify-center rounded-full bg-risk-low-bg text-risk-low-fg">
          <MailCheck aria-hidden className="size-6" />
        </span>
        <AuthHeading title="Check your email">
          We sent a confirmation link to <strong className="font-semibold text-foreground">{state.message}</strong>.
          Open it to finish setting up your account.
        </AuthHeading>
        <p className="text-sm text-muted-foreground">
          No email after a few minutes? Check your spam folder, or{" "}
          <Link href="/signup" className={LINK}>
            sign up again
          </Link>{" "}
          to get a new link.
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
      <form action={action} className="flex flex-col gap-5" noValidate>
        {state.error ? <FormAlert tone="error">{state.error}</FormAlert> : null}
        <Field
          label="Your name"
          name="name"
          autoComplete="name"
          placeholder="Amina Bello"
          required
          defaultValue={v.name}
          error={e.name}
        />
        <Field
          label="Work email"
          name="email"
          type="email"
          autoComplete="email"
          autoCapitalize="none"
          spellCheck={false}
          inputMode="email"
          placeholder="you@organization.com"
          hint="We will send a confirmation link here."
          required
          defaultValue={v.email}
          error={e.email}
        />
        <Field
          label="Organization"
          name="organization_name"
          autoComplete="organization"
          placeholder="Name of your bank, insurer or company"
          required
          defaultValue={v.organization_name}
          error={e.organization_name}
        />
        <div className="flex flex-col gap-1.5">
          <label htmlFor="organization_type" className="text-sm font-medium">
            Organization type
          </label>
          <Select
            id="organization_type"
            name="organization_type"
            defaultValue={v.organization_type ?? "mfb"}
            className="h-11"
          >
            {ORG_TYPES.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
        </div>
        <PasswordField
          autoComplete="new-password"
          required
          minLength={10}
          hint="A few unrelated words make a strong password."
          error={e.password}
        />
        <SubmitButton pendingText="Creating account…">Create account</SubmitButton>
      </form>
      <p className="mt-7 text-center text-sm text-muted-foreground">
        Already have an account?{" "}
        <Link href="/login" className={LINK}>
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
        <Button asChild className="h-11 w-full text-base sm:text-sm">
          <Link href="/login">Sign in</Link>
        </Button>
      </>
    );
  }
  return (
    <>
      {/* A button, not an automatic confirmation: email scanners open links and would use up the token. */}
      <AuthHeading title="Confirm your email">Click below to confirm your email address.</AuthHeading>
      <form action={action} className="flex flex-col gap-5">
        {state.error ? <FormAlert tone="error">{state.error}</FormAlert> : null}
        <input type="hidden" name="token" value={token} />
        <SubmitButton pendingText="Confirming…">Confirm email</SubmitButton>
      </form>
    </>
  );
}

export function ForgotPasswordForm() {
  const [state, action] = useActionState(requestPasswordReset, empty);
  useFocusFirstError(state);
  if (state.ok) {
    return (
      <div className="flex flex-col items-start gap-5">
        <span className="flex size-12 items-center justify-center rounded-full bg-risk-low-bg text-risk-low-fg">
          <MailCheck aria-hidden className="size-6" />
        </span>
        <AuthHeading title="Check your email">
          If an account exists for <strong className="font-semibold text-foreground">{state.values?.email}</strong>,
          we have sent a link to reset the password. It expires in 60 minutes.
        </AuthHeading>
        <Link href="/login" className={`${LINK} inline-flex items-center gap-1.5 text-sm`}>
          <ArrowLeft aria-hidden className="size-4" />
          Back to sign in
        </Link>
      </div>
    );
  }
  return (
    <>
      <AuthHeading title="Reset your password">
        Enter your work email and we will send you a reset link.
      </AuthHeading>
      <form action={action} className="flex flex-col gap-5" noValidate>
        {state.error ? <FormAlert tone="error">{state.error}</FormAlert> : null}
        <Field
          label="Work email"
          name="email"
          type="email"
          autoComplete="email"
          autoCapitalize="none"
          spellCheck={false}
          inputMode="email"
          placeholder="you@organization.com"
          required
          defaultValue={state.values?.email}
          error={state.fieldErrors?.email}
        />
        <SubmitButton pendingText="Sending…">Send reset link</SubmitButton>
      </form>
      <p className="mt-7 text-center text-sm">
        <Link href="/login" className={`${LINK} inline-flex items-center gap-1.5`}>
          <ArrowLeft aria-hidden className="size-4" />
          Back to sign in
        </Link>
      </p>
    </>
  );
}

export function ResetPasswordForm({ token }: { token: string }) {
  const [state, action] = useActionState(resetPassword, empty);
  useFocusFirstError(state);
  return (
    <>
      <AuthHeading title="Choose a new password">You will be signed out of other devices.</AuthHeading>
      <form action={action} className="flex flex-col gap-5" noValidate>
        {state.error ? <FormAlert tone="error">{state.error}</FormAlert> : null}
        <input type="hidden" name="token" value={token} />
        <PasswordField
          label="New password"
          autoComplete="new-password"
          required
          minLength={10}
          error={state.fieldErrors?.password}
        />
        <PasswordField
          label="Confirm new password"
          name="confirm"
          autoComplete="new-password"
          required
          error={state.fieldErrors?.confirm}
        />
        <SubmitButton pendingText="Saving…">Save password</SubmitButton>
      </form>
    </>
  );
}
