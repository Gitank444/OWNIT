import { createContext, useContext } from "react";
import type { Summary } from "./api";
import type { Land, ProjectMap } from "./mapModel";
import { link } from "./router";

export interface ProjectContext { summary: Summary; map: ProjectMap; reload: () => void }
export const Project = createContext<ProjectContext | null>(null);

export function useProject(): ProjectContext {
  const value = useContext(Project);
  if (!value) throw new Error("useProject needs a loaded project");
  return value;
}

export interface Move { title: string; why: string; button: string; href: string }

/** The island to work on next, and the function to start with. Untouched islands first, then the ones with least proven. */
export function weakest(map: ProjectMap): { land: Land; node: string; name: string } | null {
  const open = map.lands.filter((l) => l.owned < l.core);
  const started = (l: Land) => l.files.some((f) => map.states(f.id).some((s) => s === "owned" || s === "practised"));
  const land = open.find((l) => !started(l)) ?? [...open].sort((a, b) => a.ownedWeight / a.weight - b.ownedWeight / b.weight)[0];
  const node = land?.files.flatMap((f) => map.items(f.id)).filter((n) => n.core && n.state !== "owned")
    .sort((a, b) => Number(a.state === "practised") - Number(b.state === "practised") || (b.weight ?? 0) - (a.weight ?? 0))[0];
  return land && node ? { land, node: node.id, name: node.name } : null;
}

/** The one next step, chosen from real progress. */
export function nextMove({ summary, map }: Pick<ProjectContext, "summary" | "map">): Move {
  const { next, id, watch, entries } = summary;
  if (next.screen === "flow" && watch) {
    return { title: next.title, why: next.why, button: `Watch ${entries.find((e) => e.id === watch)?.name ?? "it"}`, href: link(id, "flow", { entry: watch }) };
  }
  const weak = next.screen === "practice" ? weakest(map) : null;
  if (weak) {
    const { land, node, name } = weak;
    return {
      title: `Take ${land.name}`, button: "Start practice", href: link(id, "practice", { node }),
      why: `${land.owned === 0 ? `None of its ${land.core} core functions ${land.core === 1 ? "is" : "are"} yours yet.` : `You own ${land.owned} of ${land.core} core functions here.`} Start with ${name}.`,
    };
  }
  const button = { break: "Break something", practice: "Start practice", interview: "Start the interview", report: "Read the report", flow: "Watch a request" }[next.screen] ?? "Start";
  return { title: next.title, why: next.why, button, href: link(id, next.screen) };
}
