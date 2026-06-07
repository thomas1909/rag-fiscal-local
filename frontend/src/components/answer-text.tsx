// Render the LLM answer text with inline [n] markers turned into clickable
// citation chips. Each resolved chip is a HoverCard that previews the cited
// passage (source, page, snippet) and, on click, scrolls the matching passage
// card into view. The LLM answers in French and is prompted to cite by `[n]`;
// we treat any `[digits]` as a citation marker.
//
// Strategy: split on /(\[\d+\])/ so every captured group is a chip and the rest
// is plain text. We resolve each marker against the citation list (for the
// source/page label) and the retrieved sources (for the snippet preview).

"use client";

import * as React from "react";
import { ArrowUpRight, FileText } from "lucide-react";
import type { Citation, RetrievedSource } from "@/lib/types";
import {
  HoverCard,
  HoverCardContent,
  HoverCardTrigger,
} from "@/components/ui/hover-card";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

const CHIP = /(\[\d+\])/g;
const SNIPPET_LEN = 320;

interface Props {
  answer: string;
  citations: Citation[];
  sources?: RetrievedSource[];
  onJumpToCitation?: (marker: number) => void;
  className?: string;
}

export function AnswerText({
  answer,
  citations,
  sources = [],
  onJumpToCitation,
  className,
}: Props) {
  const byMarker = React.useMemo(() => {
    const map = new Map<number, Citation>();
    for (const c of citations) map.set(c.marker, c);
    return map;
  }, [citations]);

  const sourceByMarker = React.useMemo(() => {
    const map = new Map<number, RetrievedSource>();
    for (const s of sources) map.set(s.marker, s);
    return map;
  }, [sources]);

  const parts = answer.split(CHIP);

  return (
    <div
      className={cn(
        "text-[0.95rem] leading-7 text-foreground whitespace-pre-wrap [text-wrap:pretty]",
        className
      )}
    >
      {parts.map((part, i) => {
        const m = /^\[(\d+)\]$/.exec(part);
        if (!m) return <React.Fragment key={i}>{part}</React.Fragment>;
        const marker = Number(m[1]);
        const cite = byMarker.get(marker);
        const src = sourceByMarker.get(marker);

        // Unresolved marker: the model cited a passage with no matching
        // retrieved source. The verifier already reports this; we just flag
        // it visually with a tooltip.
        if (!cite) {
          return (
            <Tooltip key={i}>
              <TooltipTrigger asChild>
                <span className="mx-0.5 inline-flex translate-y-[-1px] cursor-help items-center rounded-md bg-rose-100 px-1.5 py-0.5 align-baseline text-[0.7rem] font-semibold text-rose-900 line-through opacity-80 dark:bg-rose-950 dark:text-rose-200">
                  {`[${marker}]`}
                </span>
              </TooltipTrigger>
              <TooltipContent>Marqueur {marker} non résolu</TooltipContent>
            </Tooltip>
          );
        }

        const label = cite.page_number != null
          ? `${cite.source_file} · p.${cite.page_number}`
          : cite.source_file;
        const snippet = src?.text
          ? src.text.slice(0, SNIPPET_LEN).trim() +
            (src.text.length > SNIPPET_LEN ? "…" : "")
          : null;

        return (
          <HoverCard key={i} openDelay={120} closeDelay={80}>
            <HoverCardTrigger asChild>
              <button
                type="button"
                onClick={onJumpToCitation ? () => onJumpToCitation(marker) : undefined}
                className="group/cite mx-0.5 inline-flex translate-y-[-1px] items-center gap-0.5 rounded-md bg-brand/12 px-1.5 py-0.5 align-baseline text-[0.7rem] font-bold text-brand ring-1 ring-inset ring-brand/20 transition-all hover:bg-brand hover:text-brand-foreground hover:ring-brand"
                aria-label={`Citation ${marker} — ${label}`}
              >
                {marker}
              </button>
            </HoverCardTrigger>
            <HoverCardContent
              side="top"
              align="start"
              className="w-80 shadow-lg"
            >
              <div className="space-y-2">
                <div className="flex items-center gap-2">
                  <span className="grid size-6 shrink-0 place-items-center rounded-md bg-brand/12 text-brand">
                    <FileText className="size-3.5" aria-hidden />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-mono text-xs font-medium">
                      {cite.source_file}
                    </p>
                    {cite.page_number != null && (
                      <p className="text-[0.7rem] text-muted-foreground">
                        page {cite.page_number}
                        {src?.section_heading ? ` · ${src.section_heading}` : ""}
                      </p>
                    )}
                  </div>
                  <span className="rounded bg-muted px-1.5 py-0.5 font-mono text-[0.7rem] font-semibold text-muted-foreground">
                    [{marker}]
                  </span>
                </div>
                {snippet && (
                  <p className="line-clamp-5 text-xs leading-relaxed text-muted-foreground">
                    {snippet}
                  </p>
                )}
                <p className="flex items-center gap-1 text-[0.7rem] font-medium text-brand">
                  <ArrowUpRight className="size-3" aria-hidden />
                  Cliquer pour voir le passage complet
                </p>
              </div>
            </HoverCardContent>
          </HoverCard>
        );
      })}
    </div>
  );
}
