import { useSyncExternalStore } from "react";

const watch = (width: number) => (changed: () => void) => { const q = window.matchMedia(`(min-width: ${width}px)`); q.addEventListener("change", changed); return () => q.removeEventListener("change", changed); };

const watchMap = watch(768), watchPanel = watch(1024);

/** Room for a map beside the text? Phones get a way from top to bottom instead. */
export const useWide = () => useSyncExternalStore(watchMap, () => window.matchMedia("(min-width: 768px)").matches);

/** Room for the map and the side panel next to each other? */
export const useBeside = () => useSyncExternalStore(watchPanel, () => window.matchMedia("(min-width: 1024px)").matches);
