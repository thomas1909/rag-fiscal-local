// A compact circular gauge for the grounding score. Pure SVG (no chart lib),
// stroke colour follows the verdict tone. The arc animates in via a CSS
// transition on `stroke-dashoffset`.

import { cn } from "@/lib/utils";

type Tone = "success" | "warning" | "destructive" | "muted";

const TONE_STROKE: Record<Tone, string> = {
  success: "stroke-emerald-500",
  warning: "stroke-amber-500",
  destructive: "stroke-rose-500",
  muted: "stroke-zinc-400",
};

const TONE_TEXT: Record<Tone, string> = {
  success: "text-emerald-600 dark:text-emerald-400",
  warning: "text-amber-600 dark:text-amber-400",
  destructive: "text-rose-600 dark:text-rose-400",
  muted: "text-muted-foreground",
};

interface Props {
  /** 0..1 grounding score. */
  value: number;
  tone: Tone;
  /** Diameter in px. */
  size?: number;
  label?: string;
}

export function GroundingGauge({ value, tone, size = 76, label }: Props) {
  const stroke = 7;
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const pct = Math.max(0, Math.min(1, value));
  const offset = c * (1 - pct);

  return (
    <div className="flex flex-col items-center gap-1">
      <div className="relative" style={{ width: size, height: size }}>
        <svg
          width={size}
          height={size}
          viewBox={`0 0 ${size} ${size}`}
          className="-rotate-90"
          aria-hidden
        >
          <circle
            cx={size / 2}
            cy={size / 2}
            r={r}
            fill="none"
            strokeWidth={stroke}
            className="stroke-muted"
          />
          <circle
            cx={size / 2}
            cy={size / 2}
            r={r}
            fill="none"
            strokeWidth={stroke}
            strokeLinecap="round"
            strokeDasharray={c}
            strokeDashoffset={offset}
            className={cn(
              "transition-[stroke-dashoffset] duration-700 ease-out",
              TONE_STROKE[tone]
            )}
          />
        </svg>
        <div className="absolute inset-0 grid place-items-center">
          <span className={cn("text-lg font-bold tabular-nums", TONE_TEXT[tone])}>
            {Math.round(pct * 100)}
            <span className="text-xs font-semibold">%</span>
          </span>
        </div>
      </div>
      {label && (
        <span className="text-[0.68rem] font-medium uppercase tracking-wide text-muted-foreground">
          {label}
        </span>
      )}
    </div>
  );
}
