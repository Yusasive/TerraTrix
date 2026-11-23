"use client";

import { Circle, CircleAlert, CircleCheck, Eye, EyeOff, Loader2, TriangleAlert } from "lucide-react";
import { type ComponentProps, type ReactNode, useEffect, useId, useRef, useState } from "react";
import { useFormStatus } from "react-dom";

import type { FormState } from "@/app/(auth)/actions";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

type FieldProps = ComponentProps<"input"> & {
  label: string;
  name: string;
  error?: string;
  hint?: ReactNode;
  /** Sits on the label row, right-aligned (for example "Forgot password?"). */
  labelAction?: ReactNode;
};

const described = (name: string, error?: string, hint?: ReactNode, extra?: string) =>
  [error ? `${name}-error` : hint ? `${name}-hint` : undefined, extra].filter(Boolean).join(" ") || undefined;

const errorRing = "border-risk-extreme-fg focus-visible:border-risk-extreme-fg focus-visible:ring-risk-extreme-fg/15";

/**
 * Label, control and messages on a grid. A `labelAction` (for example "Forgot password?") shows on
 * the label row but comes after the control in the DOM, so keyboard users reach it after the field.
 */
function FieldShell({
  htmlFor,
  label,
  labelAction,
  control,
  below,
  className,
}: {
  htmlFor: string;
  label: string;
  labelAction?: ReactNode;
  control: ReactNode;
  below?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("grid grid-cols-[1fr_auto] gap-x-3 gap-y-1.5", className)}>
      <label htmlFor={htmlFor} className="col-start-1 row-start-1 text-sm font-medium">
        {label}
      </label>
      <div className="col-span-2 row-start-2">{control}</div>
      {labelAction ? <div className="col-start-2 row-start-1 self-baseline text-sm">{labelAction}</div> : null}
      <div className="col-span-2 row-start-3 flex flex-col gap-1.5 empty:hidden">{below}</div>
    </div>
  );
}

export function Field({ label, name, error, hint, labelAction, className, ...props }: FieldProps) {
  return (
    <FieldShell
      htmlFor={name}
      label={label}
      labelAction={labelAction}
      className={className}
      control={
        <Input
          id={name}
          name={name}
          aria-invalid={error ? true : undefined}
          aria-describedby={described(name, error, hint)}
          className={cn("h-11", error && errorRing)}
          {...props}
        />
      }
      below={<FieldMessage name={name} error={error} hint={hint} />}
    />
  );
}

function FieldMessage({ name, error, hint }: { name: string; error?: string; hint?: ReactNode }) {
  if (error) {
    return (
      <p id={`${name}-error`} className="flex items-start gap-1.5 text-sm text-risk-extreme-fg">
        <CircleAlert aria-hidden className="mt-0.5 size-4 shrink-0" />
        {error}
      </p>
    );
  }
  return hint ? (
    <p id={`${name}-hint`} className="text-sm text-muted-foreground">
      {hint}
    </p>
  ) : null;
}

/**
 * Password input with a show/hide control and a Caps Lock warning. With `minLength` it also shows,
 * live, whether the length rule is met, so people learn the rule before the server has to tell them.
 */
export function PasswordField({
  label = "Password",
  name = "password",
  error,
  hint,
  labelAction,
  minLength,
  className,
  ...props
}: Omit<FieldProps, "label" | "name" | "type"> & { label?: string; name?: string }) {
  const [visible, setVisible] = useState(false);
  const [capsLock, setCapsLock] = useState(false);
  const [length, setLength] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const ruleId = useId();

  // React clears a form after its action runs; keep the length indicator honest.
  useEffect(() => {
    const form = input.current?.form;
    const reset = () => setLength(0);
    form?.addEventListener("reset", reset);
    return () => form?.removeEventListener("reset", reset);
  }, []);

  const met = minLength !== undefined && length >= minLength;
  return (
    <FieldShell
      htmlFor={name}
      label={label}
      labelAction={labelAction}
      className={className}
      control={
        <div className="relative">
          <Input
            ref={input}
            id={name}
            name={name}
            type={visible ? "text" : "password"}
            autoCapitalize="none"
            spellCheck={false}
            minLength={minLength}
            aria-invalid={error ? true : undefined}
            aria-describedby={described(name, error, hint, minLength !== undefined ? ruleId : undefined)}
            className={cn("h-11 pr-11", error && errorRing)}
            onChange={(e) => setLength(e.target.value.length)}
            onKeyDown={(e) => setCapsLock(e.getModifierState("CapsLock"))}
            onKeyUp={(e) => setCapsLock(e.getModifierState("CapsLock"))}
            onBlur={() => setCapsLock(false)}
            {...props}
          />
          <button
            type="button"
            onClick={() => setVisible((v) => !v)}
            aria-label={visible ? "Hide password" : "Show password"}
            aria-pressed={visible}
            className="absolute top-1/2 right-1 flex size-9 -translate-y-1/2 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
          >
            {visible ? <EyeOff aria-hidden className="size-4" /> : <Eye aria-hidden className="size-4" />}
          </button>
        </div>
      }
      below={
        <>
          {capsLock ? (
            <p role="status" className="flex items-center gap-1.5 text-sm text-risk-moderate-fg">
              <TriangleAlert aria-hidden className="size-4 shrink-0" />
              Caps Lock is on
            </p>
          ) : null}
          <FieldMessage name={name} error={error} hint={hint} />
          {minLength !== undefined ? (
            <p
              id={ruleId}
              className={cn("flex items-center gap-1.5 text-sm transition-colors", met ? "text-risk-low-fg" : "text-muted-foreground")}
            >
              {met ? <CircleCheck aria-hidden className="size-4 shrink-0" /> : <Circle aria-hidden className="size-4 shrink-0 opacity-50" />}
              At least {minLength} characters
              <span className="sr-only">{met ? " (done)" : " (not yet)"}</span>
            </p>
          ) : null}
        </>
      }
    />
  );
}

export function SubmitButton({ children, pendingText }: { children: string; pendingText: string }) {
  const { pending } = useFormStatus();
  const slow = useSlow(pending, 4000);
  return (
    <div className="mt-1 flex flex-col gap-2">
      <Button type="submit" className="h-11 w-full text-base sm:text-sm" disabled={pending} aria-disabled={pending}>
        {pending ? <Loader2 aria-hidden className="animate-spin motion-reduce:animate-none" /> : null}
        {pending ? pendingText : children}
      </Button>
      {pending && slow ? (
        <p role="status" className="text-center text-xs text-muted-foreground">
          Still working: the server is waking up after a quiet spell. This can take up to a minute.
        </p>
      ) : null}
    </div>
  );
}

/** True once `active` has stayed true for `ms`. */
function useSlow(active: boolean, ms: number): boolean {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (!active) return;
    const timer = setTimeout(() => setSlow(true), ms);
    return () => {
      clearTimeout(timer);
      setSlow(false);
    };
  }, [active, ms]);
  return slow;
}

export function FormAlert({ tone, children }: { tone: "error" | "success"; children: string }) {
  const Icon = tone === "error" ? CircleAlert : CircleCheck;
  return (
    <p
      role={tone === "error" ? "alert" : "status"}
      className={cn(
        "flex items-start gap-2 rounded-md px-3 py-2.5 text-sm",
        tone === "error" ? "bg-risk-extreme-bg text-risk-extreme-fg" : "bg-risk-low-bg text-risk-low-fg",
      )}
    >
      <Icon aria-hidden className="mt-0.5 size-4 shrink-0" />
      <span>{children}</span>
    </p>
  );
}

export function AuthHeading({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="mb-7 flex flex-col gap-2">
      <h1 className="text-[1.75rem] leading-tight font-semibold tracking-tight">{title}</h1>
      {children ? <p className="text-[0.9375rem] leading-relaxed text-muted-foreground">{children}</p> : null}
    </div>
  );
}

/** After a failed submit, move keyboard focus to the first field with a problem. */
export function useFocusFirstError(state: FormState) {
  useEffect(() => {
    if (state.fieldErrors) document.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus();
  }, [state]);
}
