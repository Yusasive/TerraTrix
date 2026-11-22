"use client";

import { Search } from "lucide-react";
import { useEffect, useRef } from "react";

import { Input } from "@/components/ui/input";

/** Plain GET form (works without JS) with "/" and Ctrl/Cmd+K to jump to it. */
export function SearchBox() {
  const ref = useRef<HTMLInputElement>(null);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const t = e.target as HTMLElement | null;
      const typing = t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable);
      if ((e.key === "k" && (e.metaKey || e.ctrlKey)) || (e.key === "/" && !typing)) {
        e.preventDefault();
        ref.current?.focus();
        ref.current?.select();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <form action="/explorer" role="search" className="relative flex-1 lg:max-w-lg">
      <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-muted-foreground" />
      <label htmlFor="global-search" className="sr-only">
        Go to coordinates in the risk explorer
      </label>
      <Input
        ref={ref}
        id="global-search"
        name="q"
        type="search"
        placeholder="Go to coordinates, e.g. 12.0, 8.52"
        className="h-10 rounded-lg border-transparent bg-muted pr-12 pl-10 hover:border-input focus-visible:bg-card [&::-webkit-search-cancel-button]:appearance-none"
      />
      <kbd
        aria-hidden
        className="pointer-events-none absolute top-1/2 right-3 hidden -translate-y-1/2 rounded border border-border bg-card px-1.5 py-0.5 text-[11px] font-medium text-muted-foreground sm:block"
      >
        /
      </kbd>
    </form>
  );
}
