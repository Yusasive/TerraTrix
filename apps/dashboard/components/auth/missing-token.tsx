import type { Route } from "next";
import Link from "next/link";

import { AuthHeading } from "@/components/auth/fields";

export function MissingToken({ what, retryHref }: { what: string; retryHref: Route }) {
  return (
    <>
      <AuthHeading title="This link is incomplete">
        Open the {what} link from your email again, or request a new one.
      </AuthHeading>
      <Link href={retryHref} className="text-sm font-medium text-forest underline-offset-4 hover:underline">
        Request a new link
      </Link>
    </>
  );
}
