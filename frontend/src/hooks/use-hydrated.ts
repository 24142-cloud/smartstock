import { useSyncExternalStore } from "react";

const subscribe = () => () => {};

/**
 * `false` on the server and during hydration, `true` afterwards. For data the browser may
 * already hold when a streamed section hydrates (a query the header loaded first): showing
 * it only once hydrated keeps the first client render identical to the server's.
 */
export function useHydrated(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => true,
    () => false,
  );
}
