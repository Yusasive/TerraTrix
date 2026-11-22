import { BookOpen, KeyRound } from "lucide-react";
import type { Metadata } from "next";

import { CreateKeyForm } from "@/components/developers/create-key-form";
import { RevokeButton } from "@/components/developers/revoke-button";
import { PageHeader } from "@/components/shell/page-header";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { apiRequest } from "@/lib/api/server";
import { accessToken, requireUser } from "@/lib/auth/session";

export const metadata: Metadata = { title: "Developers" };

type ApiKey = {
  id: string;
  label: string;
  environment: "live" | "test";
  prefix: string;
  scopes: string[];
  created_at: string;
  last_used_at: string | null;
  revoked_at: string | null;
};

const KEY_ROLES = new Set(["owner", "admin", "developer"]);

const date = (iso: string | null) =>
  iso
    ? new Intl.DateTimeFormat("en-NG", { dateStyle: "medium", timeStyle: "short", timeZone: "Africa/Lagos" }).format(
        new Date(iso),
      )
    : "Never";

export default async function DevelopersPage() {
  const me = await requireUser();
  const role = me.organization.role;
  const header = (
    <PageHeader title="Developers" description="API keys for your loan management system or scripts." />
  );
  if (!KEY_ROLES.has(role)) {
    return (
      <>
        {header}
        <Card>
          <EmptyState icon={KeyRound} title="API keys are managed by admins and developers" className="py-16">
            Ask an owner or admin of {me.organization.organization_name} for access.
          </EmptyState>
        </Card>
      </>
    );
  }

  const result = await apiRequest<{ data: ApiKey[] }>("/api/v1/api-keys", { accessToken: await accessToken() });
  const keys = result.ok ? result.data.data : [];

  return (
    <>
      {header}
      <div className="flex flex-col gap-4">
        <Card>
          <CardHeader>
            <CardTitle>Create an API key</CardTitle>
            <CardDescription>
              Send it as <code className="text-xs tabular-nums">Authorization: Bearer tt_test_…</code>
            </CardDescription>
          </CardHeader>
          <CardContent>
            <CreateKeyForm canCreateLive={role !== "developer"} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Your keys</CardTitle>
            <CardDescription>Only the first characters of each key are kept on display.</CardDescription>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            {!result.ok ? (
              <p className="text-sm text-risk-extreme-fg">{result.problem.detail}</p>
            ) : keys.length === 0 ? (
              <EmptyState icon={KeyRound} title="No API keys yet" className="py-8">
                Create a test key above to start calling the sandbox.
              </EmptyState>
            ) : (
              <table className="w-full min-w-[640px] text-left text-sm">
                <thead className="text-xs text-muted-foreground">
                  <tr className="border-b border-border">
                    <th className="py-2 pr-4 font-medium">Label</th>
                    <th className="py-2 pr-4 font-medium">Key</th>
                    <th className="py-2 pr-4 font-medium">Environment</th>
                    <th className="py-2 pr-4 font-medium">Last used</th>
                    <th className="py-2 pr-4 font-medium">Created</th>
                    <th className="py-2 font-medium">
                      <span className="sr-only">Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {keys.map((k) => (
                    <tr key={k.id} className={k.revoked_at ? "border-b border-border text-muted-foreground" : "border-b border-border"}>
                      <td className="py-3 pr-4 font-medium">{k.label}</td>
                      <td className="py-3 pr-4 text-xs tabular-nums">{k.prefix}…</td>
                      <td className="py-3 pr-4">
                        {k.revoked_at ? (
                          <Badge>Revoked</Badge>
                        ) : k.environment === "live" ? (
                          <Badge tone="success">Live</Badge>
                        ) : (
                          <Badge tone="info">Test</Badge>
                        )}
                      </td>
                      <td className="py-3 pr-4">{date(k.last_used_at)}</td>
                      <td className="py-3 pr-4">{date(k.created_at)}</td>
                      <td className="py-3 text-right">
                        {k.revoked_at || (role === "developer" && k.environment === "live") ? null : (
                          <RevokeButton id={k.id} label={k.label} />
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </CardContent>
        </Card>

        <p className="flex items-center gap-1.5 text-sm text-muted-foreground">
          <BookOpen aria-hidden className="size-4" />
          API reference and guides: docs.terratrix.io (published with the sandbox launch).
        </p>
      </div>
    </>
  );
}
