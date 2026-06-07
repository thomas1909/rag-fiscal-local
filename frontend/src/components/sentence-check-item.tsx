// One sentence-check row, mirroring the verifier's per-sentence verdict.
// Rendered as a card with a status icon, a coloured left accent, the sentence
// text, the lexical/embedding metrics, and (on failure) the flagged figures.
//
// Per the verifier design (CLAUDE.md):
//   - supported (no claim / claim with all figures in cited chunk) → ✅
//   - claim with figures present in another retrieved chunk → ❌ mal cité
//   - claim with figures present in NO retrieved chunk        → ❌ hallucination

import { CheckCircle2, Minus, XCircle } from "lucide-react";
import type { SentenceCheck } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

interface Props {
  check: SentenceCheck;
  index: number;
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <span className="inline-flex items-center gap-1">
      <span>{label}</span>
      <span className="font-mono text-foreground/80">{value}</span>
    </span>
  );
}

export function SentenceCheckItem({ check, index }: Props) {
  // Non-claim sentences are not verifiable — render as a quiet note rather
  // than a verdict row.
  if (!check.is_claim) {
    return (
      <div className="flex items-start gap-2.5 rounded-lg border border-dashed bg-muted/30 px-3 py-2 text-sm text-muted-foreground">
        <Minus className="mt-0.5 size-4 shrink-0 opacity-60" aria-hidden />
        <span className="min-w-0 flex-1">
          <span className="mr-2 font-mono text-[0.7rem] opacity-60">
            {index + 1}
          </span>
          {check.sentence}
        </span>
        <Badge variant="muted" className="shrink-0 font-normal">
          non vérifiable
        </Badge>
      </div>
    );
  }

  const ok = check.supported;
  const misCited = check.figure_findings.filter((f) => f.status === "mal cité");
  const hallucinated = check.figure_findings.filter(
    (f) => f.status === "hallucination"
  );

  return (
    <div
      className={cn(
        "relative overflow-hidden rounded-lg border pl-4 pr-3 py-2.5 text-sm transition-colors",
        ok
          ? "border-emerald-500/25 bg-emerald-50/50 dark:bg-emerald-950/20"
          : "border-rose-500/25 bg-rose-50/50 dark:bg-rose-950/20"
      )}
    >
      {/* Coloured left accent. */}
      <span
        className={cn(
          "absolute inset-y-0 left-0 w-1",
          ok ? "bg-emerald-500" : "bg-rose-500"
        )}
        aria-hidden
      />
      <div className="flex items-start gap-2.5">
        {ok ? (
          <CheckCircle2
            className="mt-0.5 size-4 shrink-0 text-emerald-600 dark:text-emerald-400"
            aria-label="Phrase étayée"
          />
        ) : (
          <XCircle
            className="mt-0.5 size-4 shrink-0 text-rose-600 dark:text-rose-400"
            aria-label="Phrase non étayée"
          />
        )}
        <div className="min-w-0 flex-1">
          <p className="text-foreground">{check.sentence}</p>

          <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[0.72rem] text-muted-foreground">
            <Metric label="lexical" value={check.lexical_overlap.toFixed(2)} />
            <span aria-hidden className="text-border">|</span>
            <Metric
              label="embedding"
              value={check.embedding_similarity.toFixed(2)}
            />
            {check.cited_markers.length > 0 && (
              <>
                <span aria-hidden className="text-border">|</span>
                <span className="inline-flex items-center gap-1">
                  citée
                  {check.cited_markers.map((m) => (
                    <span
                      key={m}
                      className="rounded bg-brand/12 px-1 font-mono font-semibold text-brand"
                    >
                      [{m}]
                    </span>
                  ))}
                </span>
              </>
            )}
          </div>

          {!ok && (misCited.length > 0 || hallucinated.length > 0) && (
            <ul className="mt-2 space-y-1.5">
              {misCited.map((f) => (
                <li
                  key={`mis-${f.figure}`}
                  className="flex flex-wrap items-center gap-1.5 text-xs"
                >
                  <Badge variant="warning" title="Figure présente dans un autre passage récupéré">
                    mal cité
                  </Badge>
                  <span className="text-muted-foreground">
                    <span className="font-mono font-semibold text-foreground">
                      {f.figure}
                    </span>{" "}
                    se trouve dans{" "}
                    {f.found_in.map((m) => (
                      <span key={m} className="font-mono font-semibold">
                        [{m}]{" "}
                      </span>
                    ))}
                  </span>
                </li>
              ))}
              {hallucinated.map((f) => (
                <li
                  key={`hal-${f.figure}`}
                  className="flex flex-wrap items-center gap-1.5 text-xs"
                >
                  <Badge variant="destructive" title="Figure absente de tous les passages récupérés">
                    hallucination
                  </Badge>
                  <span className="text-muted-foreground">
                    <span className="font-mono font-semibold text-foreground">
                      {f.figure}
                    </span>{" "}
                    introuvable dans le corpus récupéré
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
