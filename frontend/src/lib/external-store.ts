// Minimal external-store helper implementing the React 19 recommended pattern:
// `useSyncExternalStore` — subscribes to an external source (storage events,
// media queries, intervals…) without the `setState-in-effect` anti-pattern.
// Both the theme preference and the /health polling can use this.
//
// Why not `useEffect` + `setState`?
//   React 19's strict lint (`react-hooks/set-state-in-effect`) flags any
//   `useEffect` that calls `setState` synchronously in its body, because the
//   only legitimate use of an effect is to (a) sync an external system with
//   React state, or (b) subscribe to an external system and call `setState`
//   in a *callback*. `useSyncExternalStore` is the built-in primitive for
//   case (b); it handles the subscribe / unsubscribe lifecycle correctly and
//   is concurrency-safe.

import * as React from "react";

export interface ExternalStore<T> {
  getSnapshot: () => T;
  subscribe: (onChange: () => void) => () => void;
  /** Equality function for snapshots. Default: `Object.is`. */
  isEqual?: (a: T, b: T) => boolean;
}

export function useExternalStore<T>(store: ExternalStore<T>): T {
  return React.useSyncExternalStore(
    store.subscribe,
    store.getSnapshot,
    store.getSnapshot,
  );
}
