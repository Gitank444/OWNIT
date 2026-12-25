import { useMemo, useSyncExternalStore } from "react";

export interface Route { project: string | null; screen: string; params: URLSearchParams }

export function parse(hash: string): Route {
  const [path = "", search = ""] = hash.replace(/^#\/?/, "").split("?");
  const parts = path.split("/");
  const params = new URLSearchParams(search);
  if (parts[0] === "p" && parts[1]) return { project: parts[1], screen: parts[2] || "map", params };
  return { project: null, screen: parts[0] || "start", params };
}

export function link(project: string, screen: string, params: Record<string, string> = {}): string {
  const search = new URLSearchParams(params).toString();
  return `#/p/${project}/${screen}${search ? `?${search}` : ""}`;
}

export const go = (to: string) => { window.location.hash = to; };

export function useRoute(): Route {
  const hash = useSyncExternalStore(
    (changed) => {
      window.addEventListener("hashchange", changed);
      return () => window.removeEventListener("hashchange", changed);
    },
    () => window.location.hash,
  );
  return useMemo(() => parse(hash), [hash]);
}
