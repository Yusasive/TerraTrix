import Link from "next/link";

import { Logo } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";

export default function NotFound() {
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-6 px-4 text-center">
      <Logo tagline />
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold">Page not found</h1>
        <p className="text-sm text-muted-foreground">The page you asked for doesn&apos;t exist or has moved.</p>
      </div>
      <Button asChild>
        <Link href="/overview">Back to overview</Link>
      </Button>
    </main>
  );
}
