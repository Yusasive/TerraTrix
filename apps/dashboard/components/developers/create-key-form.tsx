"use client";

import { Check, Copy, KeyRound, TriangleAlert } from "lucide-react";
import { useActionState, useState } from "react";

import { type CreateKeyState, createKey } from "@/app/(app)/developers/actions";
import { Field, FormAlert, SubmitButton } from "@/components/auth/fields";

function CopyButton({ value }: { value: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      onClick={async () => {
        await navigator.clipboard.writeText(value);
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
      }}
      className="inline-flex h-9 items-center gap-1.5 rounded-md border border-border bg-card px-3 text-sm font-medium hover:bg-accent"
    >
      {copied ? <Check aria-hidden className="size-4 text-risk-low-fg" /> : <Copy aria-hidden className="size-4" />}
      {copied ? "Copied" : "Copy"}
    </button>
  );
}

export function CreateKeyForm({ canCreateLive }: { canCreateLive: boolean }) {
  const [state, action] = useActionState<CreateKeyState, FormData>(createKey, {});
  return (
    <div className="flex flex-col gap-4">
      {state.created ? (
        <div role="status" className="flex flex-col gap-3 rounded-lg border border-gold bg-[#fbf6ea] p-4">
          <p className="flex items-center gap-2 text-sm font-semibold">
            <TriangleAlert aria-hidden className="size-4 text-risk-moderate-fg" />
            Copy your new key now. You will not be able to see it again.
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <code className="min-w-0 flex-1 rounded-md bg-card px-3 py-2 text-sm tabular-nums break-all">
              {state.created.key}
            </code>
            <CopyButton value={state.created.key} />
          </div>
          <p className="text-xs text-muted-foreground">
            Store it in your loan system&apos;s secret settings, never in code or chat. If it leaks, revoke it below.
          </p>
        </div>
      ) : null}
      <form action={action} className="grid gap-4 sm:grid-cols-[1fr_auto_auto] sm:items-end">
        {state.error ? (
          <div className="sm:col-span-3">
            <FormAlert tone="error">{state.error}</FormAlert>
          </div>
        ) : null}
        <Field label="Label" name="label" required maxLength={60} placeholder="e.g. Loan system (staging)" />
        <fieldset className="flex flex-col gap-1.5">
          <legend className="mb-1.5 text-sm font-medium">Environment</legend>
          <div className="flex h-10 items-center gap-4 text-sm">
            <label className="flex items-center gap-1.5">
              <input type="radio" name="environment" value="test" defaultChecked className="accent-forest" /> Test
            </label>
            <label className={canCreateLive ? "flex items-center gap-1.5" : "flex items-center gap-1.5 text-muted-foreground"}>
              <input type="radio" name="environment" value="live" disabled={!canCreateLive} className="accent-forest" /> Live
            </label>
          </div>
        </fieldset>
        <div className="sm:w-40">
          <SubmitButton pendingText="Creating…">Create key</SubmitButton>
        </div>
      </form>
      <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
        <KeyRound aria-hidden className="size-3.5" />
        Test keys work on the sandbox at no cost. Live keys need a signed data processing agreement.
      </p>
    </div>
  );
}
