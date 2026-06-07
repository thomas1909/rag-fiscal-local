// Light/dark theme via `useSyncExternalStore` — no `useEffect` + setState
// anti-pattern (React 19's `react-hooks/set-state-in-effect` rule).
//
// The theme is "external state": it lives in localStorage and follows the OS
// preference until the user toggles. We expose a tiny store that
//   - reads the current value synchronously from localStorage / matchMedia
//   - subscribes to both `storage` and `matchMedia` change events
// `useSyncExternalStore` is the React 19 primitive for that.

"use client";

import * as React from "react";

type Theme = "light" | "dark";
type Listener = () => void;

const STORAGE_KEY = "rag-frontend-theme";

function read(): Theme {
  if (typeof window === "undefined") return "light";
  try {
    const t = window.localStorage.getItem(STORAGE_KEY);
    if (t === "light" || t === "dark") return t;
  } catch {
    /* localStorage may throw in private mode */
  }
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

let current: Theme = "light"; // hydrated lazily on the first getSnapshot
let hydrated = false;
const listeners = new Set<Listener>();

function notify(): void {
  listeners.forEach((l) => l());
}

function apply(next: Theme): void {
  if (next === current) return;
  current = next;
  if (typeof document !== "undefined") {
    document.documentElement.classList.toggle("dark", next === "dark");
  }
  try {
    window.localStorage.setItem(STORAGE_KEY, next);
  } catch {
    /* ignore */
  }
  notify();
}

const themeStore = {
  getSnapshot: (): Theme => {
    if (!hydrated) {
      hydrated = true;
      current = read();
      // Reflect the hydrated value in the DOM class — the pre-paint script
      // may have set it to a different value, so we re-assert here.
      if (typeof document !== "undefined") {
        document.documentElement.classList.toggle("dark", current === "dark");
      }
    }
    return current;
  },
  subscribe: (onChange: Listener): (() => void) => {
    if (typeof window === "undefined") return () => undefined;
    listeners.add(onChange);
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onStorage = (e: StorageEvent) => {
      if (e.key !== STORAGE_KEY) return;
      if (e.newValue === "light" || e.newValue === "dark") {
        current = e.newValue;
        notify();
      } else if (e.newValue === null) {
        current = mq.matches ? "dark" : "light";
        notify();
      }
    };
    const onMq = (e: MediaQueryListEvent) => {
      // Only follow OS preference if the user hasn't explicitly chosen.
      const stored = window.localStorage.getItem(STORAGE_KEY);
      if (stored === "light" || stored === "dark") return;
      current = e.matches ? "dark" : "light";
      notify();
    };
    window.addEventListener("storage", onStorage);
    mq.addEventListener("change", onMq);
    return () => {
      listeners.delete(onChange);
      window.removeEventListener("storage", onStorage);
      mq.removeEventListener("change", onMq);
    };
  },
};

function setTheme(next: Theme): void {
  apply(next);
}

const ThemeCtx = React.createContext<{
  theme: Theme;
  setTheme: (t: Theme) => void;
  toggle: () => void;
} | null>(null);

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const theme = React.useSyncExternalStore(
    themeStore.subscribe,
    themeStore.getSnapshot,
    () => "light" as Theme, // server snapshot
  );
  const value = React.useMemo(
    () => ({
      theme,
      setTheme,
      toggle: () => setTheme(theme === "dark" ? "light" : "dark"),
    }),
    [theme],
  );
  return <ThemeCtx.Provider value={value}>{children}</ThemeCtx.Provider>;
}

export function useTheme() {
  const ctx = React.useContext(ThemeCtx);
  if (!ctx) throw new Error("useTheme must be used inside <ThemeProvider>");
  return ctx;
}

/**
 * Inline script rendered in <head> to set the right theme class BEFORE first
 * paint, eliminating the flash-of-wrong-theme on reload. Mirrors the
 * synchronous read path above so the value matches what React picks up.
 */
export const themeInitScript = `
(function() {
  try {
    var t = localStorage.getItem('${STORAGE_KEY}');
    if (t !== 'light' && t !== 'dark') {
      t = window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    }
    if (t === 'dark') document.documentElement.classList.add('dark');
  } catch (e) {}
})();
`;
