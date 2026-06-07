// Polls /health on a soft interval and exposes the latest snapshot through
// `useSyncExternalStore`. No `useEffect` + setState anti-pattern (React 19
// strict lint).
//
// The interval is owned by the store (singleton) so it ticks even when no
// component is mounted — but that's intentional: the badge in the header
// mounts immediately, and we never want the API to be checked on every
// component remount. We pause the interval while `document.hidden`.

"use client";

import { Activity } from "lucide-react";
import { api, ApiError, API_BASE_URL } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { useExternalStore } from "@/lib/external-store";

type Status = "loading" | "ok" | "down";

export interface HealthState {
  status: Status;
  llm?: string;
  embedding?: string;
  lastChecked?: number;
  detail?: string;
}

const POLL_MS = 30_000;

let state: HealthState = { status: "loading" };
let timer: number | null = null;
const listeners = new Set<() => void>();

function notify(): void {
  listeners.forEach((l) => l());
}

async function check(): Promise<void> {
  // One controller for the whole ping — we don't abort a previous check.
  try {
    const h = await api.health();
    state = {
      status: "ok",
      llm: h.llm_model,
      embedding: h.embedding_model,
      lastChecked: Date.now(),
    };
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") return;
    state = {
      status: "down",
      lastChecked: Date.now(),
      detail: err instanceof ApiError ? err.message : String(err),
    };
  }
  notify();
}

function start(): void {
  if (typeof window === "undefined" || timer != null) return;
  void check();
  timer = window.setInterval(() => {
    if (document.hidden) return;
    void check();
  }, POLL_MS);
}

const healthStore = {
  getSnapshot: (): HealthState => state,
  subscribe: (onChange: () => void): (() => void) => {
    if (typeof window === "undefined") return () => undefined;
    listeners.add(onChange);
    start();
    // Re-check when the tab becomes visible again.
    const onVis = () => {
      if (!document.hidden) void check();
    };
    document.addEventListener("visibilitychange", onVis);
    return () => {
      listeners.delete(onChange);
      document.removeEventListener("visibilitychange", onVis);
      // We deliberately do NOT clear the interval — the header is always
      // mounted, and a one-off ping every 30s is cheap.
    };
  },
};

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-4">
      <span className="text-muted-foreground">{label}</span>
      <span className="font-mono text-[0.7rem] text-foreground">{value}</span>
    </div>
  );
}

export function HealthBadge() {
  const s = useExternalStore(healthStore);

  const trigger =
    s.status === "loading" ? (
      <Badge variant="muted" className="cursor-default gap-1.5">
        <Activity className="size-3 animate-pulse" aria-hidden />
        API…
      </Badge>
    ) : s.status === "ok" ? (
      <Badge variant="success" className="cursor-default gap-1.5">
        <span className="relative flex size-2" aria-hidden>
          <span className="absolute inline-flex size-full animate-ping rounded-full bg-emerald-500 opacity-60" />
          <span className="relative inline-flex size-2 rounded-full bg-emerald-500" />
        </span>
        API en ligne
      </Badge>
    ) : (
      <Badge variant="destructive" className="cursor-default gap-1.5">
        <span
          className="size-2 animate-pulse rounded-full bg-white/90"
          aria-hidden
        />
        API hors ligne
      </Badge>
    );

  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span tabIndex={0} className="outline-none">
          {trigger}
        </span>
      </TooltipTrigger>
      <TooltipContent
        side="bottom"
        align="end"
        className="w-64 bg-popover p-3 text-popover-foreground shadow-md"
      >
        <div className="space-y-2 text-xs">
          <div className="flex items-center justify-between">
            <span className="font-semibold">État de l&rsquo;API</span>
            <span
              className={
                s.status === "ok"
                  ? "text-emerald-600 dark:text-emerald-400"
                  : s.status === "down"
                    ? "text-rose-600 dark:text-rose-400"
                    : "text-muted-foreground"
              }
            >
              {s.status === "ok"
                ? "joignable"
                : s.status === "down"
                  ? "injoignable"
                  : "vérification…"}
            </span>
          </div>
          <Separator />
          <Row label="Endpoint" value={API_BASE_URL.replace(/^https?:\/\//, "")} />
          {s.status === "ok" && (
            <>
              {s.llm && <Row label="LLM" value={s.llm} />}
              {s.embedding && <Row label="Embeddings" value={s.embedding} />}
            </>
          )}
          {s.status === "down" && s.detail && (
            <p className="text-rose-600 dark:text-rose-400">{s.detail}</p>
          )}
          {s.lastChecked && (
            <p className="text-[0.68rem] text-muted-foreground">
              Vérifié à {new Date(s.lastChecked).toLocaleTimeString("fr-FR")}
            </p>
          )}
        </div>
      </TooltipContent>
    </Tooltip>
  );
}
