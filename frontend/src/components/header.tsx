// App header: brand wordmark + tagline + /health badge + theme toggle.
// Server Component shell; the interactive bits (health polling, theme toggle)
// are client components imported below.

import { Sparkles } from "lucide-react";
import Link from "next/link";
import { HealthBadge } from "@/components/health-badge";
import { ThemeToggle } from "@/components/theme-toggle";
import { Badge } from "@/components/ui/badge";

export function Header() {
  return (
    <header className="sticky top-0 z-30 w-full border-b border-border/70 bg-background/70 backdrop-blur-xl supports-[backdrop-filter]:bg-background/55">
      {/* Hairline brand gradient sitting on the bottom edge of the header. */}
      <div
        className="pointer-events-none absolute inset-x-0 bottom-0 h-px bg-gradient-to-r from-transparent via-brand/40 to-transparent"
        aria-hidden
      />
      <div className="mx-auto flex h-15 max-w-6xl items-center gap-3 px-4 sm:px-6">
        <Link
          href="/"
          className="group flex items-center gap-2.5 font-semibold tracking-tight"
        >
          <span className="relative grid size-8 place-items-center rounded-lg bg-gradient-to-br from-brand to-brand-2 text-brand-foreground shadow-sm shadow-brand/30 transition-transform group-hover:scale-105">
            <Sparkles className="size-4" aria-hidden />
          </span>
          <span className="flex flex-col leading-none">
            <span className="brand-gradient text-[0.95rem] font-bold">
              RAG&nbsp;Fiscal
            </span>
            <span className="mt-0.5 text-[0.62rem] font-medium text-muted-foreground">
              grounded · vérifié · local
            </span>
          </span>
        </Link>

        <Badge
          variant="muted"
          className="ml-1 hidden font-normal md:inline-flex"
        >
          Documentation fiscale française
        </Badge>

        <span className="flex-1" />

        <HealthBadge />
        <ThemeToggle />
      </div>
    </header>
  );
}
