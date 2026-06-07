// The Question page. One <form> that POSTs to /query, with a result pane that
// renders the grounded answer + the verification report.
//
// Design notes:
//   - Pure Client Component: the API lives on a different port (localhost:8000)
//     and we want responsive state without SSR.
//   - React 19's `useTransition` keeps the input responsive while the cold
//     /query runs (up to ~2 min on a 4 GB GPU).
//   - Refusal messages from the API are surfaced with the EXACT configured
//     string (per CLAUDE.md hard rule) — no rewrite, no translation.
//   - 503 (backend down) raises an inline Alert AND a sonner toast.

"use client";

import * as React from "react";
import {
  AlertTriangle,
  CornerDownLeft,
  Ban,
  FileSearch,
  Layers,
  ServerCrash,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { toast } from "sonner";
import { AnswerText } from "@/components/answer-text";
import { GroundingGauge } from "@/components/grounding-gauge";
import { SentenceCheckItem } from "@/components/sentence-check-item";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Kbd, KbdGroup } from "@/components/ui/kbd";
import { Progress } from "@/components/ui/progress";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { ApiError, api, API_BASE_URL } from "@/lib/api";
import type { QueryResponse, RetrievedSource } from "@/lib/types";
import { cn } from "@/lib/utils";

const SUGGESTIONS = [
  "Quel est le plafond du quotient familial ?",
  "Barème de l'impôt sur le revenu",
  "Case 2042 — revenus fonciers",
];

const TOP_K = 5;

type Tone = "success" | "warning" | "destructive" | "muted";

function verdictTone(r: QueryResponse): Tone {
  if (r.refused) return "muted";
  if (r.n_hallucinated > 0) return "destructive";
  if (r.n_mis_cited > 0) return "warning";
  if (r.grounding_score >= 0.999) return "success";
  if (r.grounding_score >= 0.6) return "warning";
  return "destructive";
}

const VERDICT_LABEL: Record<Tone, string> = {
  success: "Réponse étayée",
  warning: "Étayage partiel",
  destructive: "Étayage insuffisant",
  muted: "Réponse refusée",
};

function formatLatency(ms: number): string {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${ms.toFixed(0)} ms`;
}

// Cross-encoder logit → relevance probability (sigmoid), shown as a bar.
function relevancePct(score: number | null): number | null {
  if (score == null || Number.isNaN(score)) return null;
  return Math.round((100 / (1 + Math.exp(-score))) * 10) / 10;
}

export default function QuestionPage() {
  const [question, setQuestion] = React.useState("");
  const [isPending, startTransition] = React.useTransition();
  const [result, setResult] = React.useState<QueryResponse | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [errorStatus, setErrorStatus] = React.useState<number | null>(null);
  const [highlightedMarker, setHighlightedMarker] = React.useState<number | null>(
    null
  );
  const sourcesRef = React.useRef<HTMLDivElement | null>(null);

  const jumpToCitation = React.useCallback((m: number) => {
    setHighlightedMarker(m);
    const el = sourcesRef.current?.querySelector<HTMLElement>(
      `[data-marker="${m}"]`
    );
    el?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, []);

  const ask = React.useCallback((q: string) => {
    const trimmed = q.trim();
    if (!trimmed) return;
    setQuestion(trimmed);
    setError(null);
    setErrorStatus(null);
    setResult(null);
    setHighlightedMarker(null);
    startTransition(async () => {
      try {
        const resp = await api.query({
          question: trimmed,
          top_k: TOP_K,
          include_trace: false,
        });
        setResult(resp);
        if (resp.refused) {
          toast.warning("Information non trouvée dans le corpus.");
        } else {
          toast.success(
            `Réponse générée · grounding ${Math.round(resp.grounding_score * 100)} %`
          );
        }
      } catch (err) {
        const status = err instanceof ApiError ? err.status ?? null : null;
        const message = err instanceof ApiError ? err.message : String(err);
        setError(message);
        setErrorStatus(status);
        if (status === 503) {
          toast.error("Backend indisponible (503)", {
            description: "Ollama ou le service de retrieval ne répond pas.",
          });
        } else if (status === 422) {
          toast.warning("Question invalide (422)");
        } else {
          toast.error("Appel à l'API échoué", { description: message });
        }
      }
    });
  }, []);

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-col gap-6 px-4 py-8 sm:px-6 lg:py-12">
      {/* ── Question form ──────────────────────────────────────────────── */}
      <Card className="overflow-hidden border-border/70 shadow-sm">
        {/* Top brand hairline. */}
        <div
          className="-mt-6 h-1 w-full bg-gradient-to-r from-brand via-brand-2 to-brand"
          aria-hidden
        />
        <CardHeader>
          <div className="flex items-center gap-2">
            <Sparkles className="size-4 text-brand" aria-hidden />
            <CardTitle className="text-xl">Poser une question fiscale</CardTitle>
          </div>
          <CardDescription>
            Réponse <strong className="font-medium text-foreground">grounded</strong>{" "}
            en français, avec citations vérifiables et contrôle déterministe
            par phrase. Backend par défaut&nbsp;: local (Ollama + rerank
            cross-encoder).
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              ask(question);
            }}
            className="flex flex-col gap-3"
          >
            <div className="relative">
              <Textarea
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ex. : Quel est le plafond du quotient familial pour 2026 ?"
                rows={3}
                disabled={isPending}
                aria-label="Votre question"
                className="resize-none pr-3 text-[0.95rem] leading-relaxed"
                onKeyDown={(e) => {
                  if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
                    e.preventDefault();
                    ask(question);
                  }
                }}
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-medium text-muted-foreground">
                  Essayer&nbsp;:
                </span>
                {SUGGESTIONS.map((s) => (
                  <button
                    type="button"
                    key={s}
                    onClick={() => ask(s)}
                    disabled={isPending}
                    className="rounded-full border border-border/70 bg-background px-3 py-1 text-xs text-muted-foreground transition-colors hover:border-brand/40 hover:bg-brand/5 hover:text-foreground disabled:opacity-50"
                  >
                    {s}
                  </button>
                ))}
              </div>

              <div className="flex items-center gap-3">
                <span className="hidden items-center gap-1.5 text-xs text-muted-foreground sm:inline-flex">
                  <KbdGroup>
                    <Kbd>⌘</Kbd>
                    <Kbd>
                      <CornerDownLeft className="size-3" />
                    </Kbd>
                  </KbdGroup>
                  pour envoyer
                </span>
                <Button
                  type="submit"
                  size="lg"
                  variant="brand"
                  disabled={isPending || question.trim().length === 0}
                >
                  {isPending ? (
                    <>
                      <Spinner />
                      Génération…
                    </>
                  ) : (
                    <>
                      <Sparkles className="size-4" aria-hidden />
                      Demander
                    </>
                  )}
                </Button>
              </div>
            </div>

            {isPending && (
              <p className="flex items-start gap-2 rounded-md bg-muted/50 px-3 py-2 text-xs text-muted-foreground">
                <Spinner className="mt-0.5 size-3.5 text-brand" />
                <span>
                  Première requête à froid ≈ 1–2&nbsp;min (chargement du
                  reranker + du modèle de génération sur GPU 4&nbsp;Go). Les
                  suivantes sont bien plus rapides.
                </span>
              </p>
            )}
          </form>
        </CardContent>
      </Card>

      {/* ── Error / backend-down banner ─────────────────────────────────── */}
      {error && !isPending && (
        <Alert
          variant="destructive"
          className="border-rose-500/30 bg-rose-50/60 dark:bg-rose-950/30"
        >
          {errorStatus === 503 ? (
            <ServerCrash className="size-4" />
          ) : (
            <AlertTriangle className="size-4" />
          )}
          <AlertTitle>
            {errorStatus === 503
              ? "Backend de génération ou de retrieval indisponible"
              : errorStatus === 422
                ? "Question invalide"
                : "Échec de l'appel à l'API"}
          </AlertTitle>
          <AlertDescription>
            <p>{error}</p>
            {errorStatus === 503 && (
              <p className="text-xs">
                Vérifiez que <code className="font-mono">ollama serve</code> et{" "}
                <code className="font-mono">uvicorn rag.api.main:app</code>{" "}
                tournent —{" "}
                <a
                  href={`${API_BASE_URL}/docs`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-0.5 font-medium underline underline-offset-2"
                >
                  {API_BASE_URL}/docs
                </a>
                .
              </p>
            )}
          </AlertDescription>
        </Alert>
      )}

      {/* ── Pending skeleton ────────────────────────────────────────────── */}
      {isPending && <ResultSkeleton />}

      {/* ── Result ──────────────────────────────────────────────────────── */}
      {result && !isPending && (
        <Result
          result={result}
          onJump={jumpToCitation}
          sourcesRef={sourcesRef}
          highlightedMarker={highlightedMarker}
        />
      )}
    </div>
  );
}

// ─── Result ────────────────────────────────────────────────────────────────
function Result({
  result,
  onJump,
  sourcesRef,
  highlightedMarker,
}: {
  result: QueryResponse;
  onJump: (marker: number) => void;
  sourcesRef: React.RefObject<HTMLDivElement | null>;
  highlightedMarker: number | null;
}) {
  const tone = verdictTone(result);

  return (
    <div className="flex flex-col gap-6">
      {/* ── Verdict bar ──────────────────────────────────────────────── */}
      <Card className="overflow-hidden">
        <CardContent className="flex flex-wrap items-center gap-x-8 gap-y-4 py-1">
          <GroundingGauge
            value={result.refused ? 0 : result.grounding_score}
            tone={tone}
            label="grounding"
          />
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-lg font-semibold tracking-tight">
                {VERDICT_LABEL[tone]}
              </span>
              {result.refused ? (
                <Badge variant="muted" className="gap-1">
                  <Ban className="size-3" /> refus
                </Badge>
              ) : (
                <>
                  {result.n_hallucinated > 0 && (
                    <Badge variant="destructive">
                      {result.n_hallucinated} hallucination
                      {result.n_hallucinated > 1 ? "s" : ""}
                    </Badge>
                  )}
                  {result.n_mis_cited > 0 && (
                    <Badge variant="warning">
                      {result.n_mis_cited} mal citée
                      {result.n_mis_cited > 1 ? "s" : ""}
                    </Badge>
                  )}
                  {result.n_hallucinated === 0 && result.n_mis_cited === 0 && (
                    <Badge variant="success" className="gap-1">
                      <ShieldCheck className="size-3" /> citations propres
                    </Badge>
                  )}
                </>
              )}
            </div>
            <p className="mt-1 text-sm text-muted-foreground">
              {result.refused
                ? "Le modèle n'a pas trouvé l'information dans le corpus récupéré."
                : `${result.n_supported}/${result.n_claims} phrase${
                    result.n_claims > 1 ? "s" : ""
                  } étayée${result.n_supported > 1 ? "s" : ""} · vérification déterministe, sans LLM-juge.`}
            </p>
          </div>
          <Separator
            orientation="vertical"
            className="hidden h-12 sm:block"
          />
          <dl className="flex gap-6 text-sm">
            <div>
              <dt className="text-xs text-muted-foreground">Backend</dt>
              <dd className="mt-0.5 font-mono text-xs font-medium">
                {result.backend}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Latence</dt>
              <dd className="mt-0.5 font-mono text-xs font-medium">
                {formatLatency(result.latency.total_ms)}
              </dd>
            </div>
          </dl>
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-3">
        {/* ── Answer + verification (left, 2 cols) ───────────────────── */}
        <div className="flex flex-col gap-6 lg:col-span-2">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Sparkles className="size-4 text-brand" aria-hidden />
                Réponse
              </CardTitle>
              <CardDescription>{result.question}</CardDescription>
            </CardHeader>
            <CardContent>
              {result.refused ? (
                <Alert className="border-border bg-muted/40">
                  <Ban className="size-4" />
                  <AlertTitle>Information non disponible</AlertTitle>
                  <AlertDescription>
                    <p className="italic text-foreground">{result.answer}</p>
                  </AlertDescription>
                </Alert>
              ) : (
                <AnswerText
                  answer={result.answer}
                  citations={result.citations}
                  sources={result.retrieved_sources}
                  onJumpToCitation={onJump}
                />
              )}
            </CardContent>
          </Card>

          {result.sentence_checks.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <ShieldCheck className="size-4 text-brand" aria-hidden />
                  Vérification par phrase
                </CardTitle>
                <CardDescription>
                  Chaque chiffre cité est confronté au passage source.
                  «&nbsp;Mal cité&nbsp;»&nbsp;: le chiffre existe dans un autre
                  passage récupéré. «&nbsp;Hallucination&nbsp;»&nbsp;: il
                  n&rsquo;existe nulle part.
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-2">
                {result.sentence_checks.map((s, i) => (
                  <SentenceCheckItem key={i} index={i} check={s} />
                ))}
              </CardContent>
            </Card>
          )}
        </div>

        {/* ── Right rail: citations + reranked passages ──────────────── */}
        <div className="flex flex-col gap-6">
          {result.citations.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Layers className="size-4 text-brand" aria-hidden />
                  Citations
                </CardTitle>
                <CardDescription>
                  Survolez un&nbsp;
                  <span className="font-mono text-brand">[n]</span> dans la
                  réponse, ou cliquez ici pour voir le passage.
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-2">
                {result.citations.map((c) => {
                  const isHit = highlightedMarker === c.marker;
                  return (
                    <button
                      type="button"
                      key={c.chunk_id}
                      onClick={() => onJump(c.marker)}
                      className={cn(
                        "flex w-full items-center gap-2.5 rounded-lg border px-3 py-2 text-left text-sm transition-all",
                        isHit
                          ? "border-brand/50 bg-brand/5 ring-1 ring-brand/20"
                          : "border-border hover:border-brand/30 hover:bg-muted/50"
                      )}
                    >
                      <Badge
                        variant={isHit ? "brand" : "outline"}
                        className="shrink-0 font-mono"
                      >
                        [{c.marker}]
                      </Badge>
                      <span className="min-w-0 flex-1 truncate font-mono text-xs text-muted-foreground">
                        {c.source_file}
                        {c.page_number != null && ` · p.${c.page_number}`}
                      </span>
                    </button>
                  );
                })}
              </CardContent>
            </Card>
          )}

          {result.retrieved_sources.length > 0 && (
            <div ref={sourcesRef}>
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-base">
                    <FileSearch className="size-4 text-brand" aria-hidden />
                    Passages rerankés
                  </CardTitle>
                  <CardDescription>
                    Classés par le cross-encoder. Score = pertinence estimée.
                  </CardDescription>
                </CardHeader>
                <CardContent className="flex flex-col gap-3">
                  {result.retrieved_sources.map((s) => (
                    <RetrievedSourceItem
                      key={s.chunk_id}
                      source={s}
                      highlighted={highlightedMarker === s.marker}
                    />
                  ))}
                </CardContent>
              </Card>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

// ─── One retrieved passage ─────────────────────────────────────────────────
function RetrievedSourceItem({
  source,
  highlighted,
}: {
  source: RetrievedSource;
  highlighted: boolean;
}) {
  const pct = relevancePct(source.rerank_score);
  return (
    <article
      data-marker={source.marker}
      className={cn(
        "scroll-mt-24 rounded-lg border p-3 text-sm transition-all",
        highlighted
          ? "border-brand/50 bg-brand/5 ring-1 ring-brand/20"
          : "border-border"
      )}
    >
      <div className="flex items-center gap-2">
        <Badge
          variant={highlighted ? "brand" : "outline"}
          className="shrink-0 font-mono"
        >
          [{source.marker}]
        </Badge>
        <span className="min-w-0 flex-1 truncate font-mono text-xs text-muted-foreground">
          {source.source_file}
          {source.page_number != null && ` · p.${source.page_number}`}
        </span>
      </div>

      {source.section_heading && (
        <p className="mt-1.5 truncate text-xs font-medium text-foreground/80">
          {source.section_heading}
        </p>
      )}

      <div className="mt-2 flex items-center gap-2">
        {pct != null ? (
          <Tooltip>
            <TooltipTrigger asChild>
              <div className="flex flex-1 items-center gap-2">
                <Progress
                  value={pct}
                  className="h-1.5 flex-1 bg-muted [&>[data-slot=progress-indicator]]:bg-gradient-to-r [&>[data-slot=progress-indicator]]:from-brand [&>[data-slot=progress-indicator]]:to-brand-2"
                />
                <span className="font-mono text-[0.7rem] tabular-nums text-muted-foreground">
                  {pct.toFixed(0)}%
                </span>
              </div>
            </TooltipTrigger>
            <TooltipContent>
              Rerank&nbsp;
              <span className="font-mono">
                {source.rerank_score?.toFixed(3) ?? "—"}
              </span>{" "}
              · RRF{" "}
              <span className="font-mono">{source.rrf_score.toFixed(4)}</span>
            </TooltipContent>
          </Tooltip>
        ) : (
          <span className="font-mono text-[0.7rem] text-muted-foreground">
            RRF {source.rrf_score.toFixed(4)}
          </span>
        )}
      </div>

      <ScrollArea className="scroll-area-thin mt-2 max-h-44">
        <p className="whitespace-pre-wrap pr-3 text-xs leading-relaxed text-muted-foreground">
          {source.text}
        </p>
      </ScrollArea>
    </article>
  );
}

// ─── Loading skeleton (matches the result layout) ─────────────────────────
function ResultSkeleton() {
  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardContent className="flex items-center gap-6 py-1">
          <Skeleton className="size-[76px] rounded-full" />
          <div className="flex-1 space-y-2">
            <Skeleton className="h-5 w-40" />
            <Skeleton className="h-4 w-64" />
          </div>
        </CardContent>
      </Card>
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="flex flex-col gap-6 lg:col-span-2">
          <Card>
            <CardHeader>
              <Skeleton className="h-5 w-28" />
            </CardHeader>
            <CardContent className="space-y-2.5">
              <Skeleton className="h-4 w-full" />
              <Skeleton className="h-4 w-11/12" />
              <Skeleton className="h-4 w-10/12" />
              <Skeleton className="h-4 w-9/12" />
            </CardContent>
          </Card>
        </div>
        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader>
              <Skeleton className="h-4 w-24" />
            </CardHeader>
            <CardContent className="space-y-2">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
