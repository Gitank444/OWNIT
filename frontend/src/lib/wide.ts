import { useSyncExternalStore } from "react";

const query = () => window.matchMedia("(min-width: 768px)");
const watch = (changed: () => void) => { const q = query(); q.addEventListener("change", changed); return () => q.removeEventListener("change", changed); };

/** Room for a map beside the text? Phones get a way from top to bottom instead. */
export const useWide = () => useSyncExternalStore(watch, () => query().matches);
