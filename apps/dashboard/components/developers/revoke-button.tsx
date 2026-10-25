"use client";

import { revokeKey } from "@/app/(app)/developers/actions";

export function RevokeButton({ id, label }: { id: string; label: string }) {
  return (
    <form
      action={revokeKey}
      onSubmit={(e) => {
        if (!confirm(`Revoke "${label}"? Systems using it will stop working immediately.`)) e.preventDefault();
      }}
    >
      <input type="hidden" name="id" value={id} />
      <button type="submit" className="text-sm font-medium text-risk-extreme-fg underline-offset-4 hover:underline">
        Revoke
      </button>
    </form>
  );
}
