import { useCallback, useEffect, useState } from "react";
import { isPublic } from "./site";

export type State = "unknown" | "seen" | "practised" | "owned";
export type Scenario = "crash" | "delete" | "signature";

export interface Brief { id: string; kind: string; name: string; file: string; line: number; certain: boolean; test: boolean }
export interface MapNode extends Brief { parent: string | null; state: State; weight?: number; core?: boolean; service?: string }
export interface MapEdge { from: string; to: string; kind: string; certain: boolean }
export interface MapData { nodes: MapNode[]; edges: MapEdge[] }

export interface Ownership {
  score: number; owned_weight: number; total_weight: number; core: number; counts: Record<State, number>;
}
/** A start point, with the length of its way and how many files it visits. */
export interface Entry extends Brief { steps: number; stops: number }
export interface Summary {
  id: string; name: string; kind: string; source: string;
  counts: Record<"files" | "functions" | "classes" | "endpoints" | "packages" | "graphs", number>;
  calls: Record<string, number>; notices: string[];
  errors: { file: string; line: number; message: string }[];
  secrets: { file: string; line: number; kind: string; test: boolean }[];
  not_analysed: { language: string; files: number }[];
  entries: Entry[]; watch: string | null; ownership: Ownership; next: { screen: string; title: string; why: string }; answered: number;
}
export interface SavedProject { id: string; name: string; kind: string; source: string; updated: number }
export interface Job {
  id: string; state: "running" | "done" | "failed"; step: string; done: number; total: number;
  project: string | null; error: { code: string; message: string } | null;
}
export interface CodeBlock { file: string; start: number; lines: string[] }
export interface LinkInfo extends Brief { link: string; how: string; sure: boolean; at_file: string; at_line: number; why: string }
export interface NodeDetail extends Brief {
  how: string; end_line: number; doc: string; uses: LinkInfo[]; used_by: LinkInfo[]; inside: Brief[];
  state: State; core: boolean; importance: { entry_points: number; dependents: number } | null;
  questions: string[]; breakable: Scenario[]; hidden: string; code?: CodeBlock;
  attrs: {
    async?: boolean; decorators?: string[]; params?: { name: string; required: boolean; default?: string }[];
    service?: string; value?: unknown; env?: string; checkpointer?: boolean | null; complete?: boolean; error?: string;
  };
}
export interface FlowStep {
  index: number; node: string; name: string; kind: string; file: string; line: number; end_line: number;
  call_file: string; call_line: number; depth: number; parent: number; text: string; certain: boolean;
  branch: string; loop: boolean; repeat: string; services: { name: string; service: string; line: number }[];
}
export interface Flow {
  entry: string; steps: FlowStep[]; cut: boolean; unclear: { node: string; text: string; file: string; line: number; reason: string }[];
}
export interface Evidence { text: string; file: string; line: number; id?: string; for?: string }
export interface Affected extends Brief { level: "will" | "may"; when: "startup" | "request" | "run"; why_may: string; chain: Evidence[] }
export interface Option { id: string; label: string; detail?: string }
export interface Question {
  id: string; kind: string; target: string; prompt: string; mode: "single" | "multi" | "order"; options: Option[];
  difficulty: number; covers: string[];
}
export interface Verdict {
  correct: boolean; repeat: boolean; right: string[]; wrong: string[]; missed: string[]; answer: string[]; explanation: Evidence[];
  notes: Record<string, string>; changes: { id: string; name: string; before: State; after: State }[]; ownership: Ownership;
}
export interface BreakResult extends Verdict {
  counts: boolean; impact: { scenario: Scenario; target: Brief; affected: Affected[]; open: string[] };
}
export interface BreakTargets { targets: (Brief & { scenarios: Scenario[]; dependents: number })[]; options: Brief[] }

export class ApiError extends Error {
  constructor(readonly code: string, message: string) {
    super(message);
  }
}

async function call<T>(method: string, url: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, {
      method, signal, headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError("offline", isPublic()
      ? "OwnIt is not answering. The website may be starting up. Try again in a minute."
      : "OwnIt is not answering. Check that the start window is still open, then try again.");
  }
  const data: unknown = await response.json().catch(() => null);
  if (response.ok) return data as T;
  const problem = (data as { error?: { code: string; message: string } } | null)?.error;
  throw new ApiError(problem?.code ?? String(response.status), problem?.message ?? "Something went wrong. Try again.");
}

export const get = <T>(url: string, signal?: AbortSignal) => call<T>("GET", url, undefined, signal);
export const post = <T>(url: string, body: unknown = {}) => call<T>("POST", url, body);
export const remove = <T>(url: string) => call<T>("DELETE", url);
export const projectUrl = (id: string, path = "") => `/api/projects/${id}${path}`;
export const query = (values: Record<string, string>) => `?${new URLSearchParams(values)}`;
export const messageOf = (error: unknown) => (error instanceof Error ? error.message : "Something went wrong.");

/** Load JSON for a screen. Keeps the old data while the same address is loaded again. */
export function useData<T>(url: string | null) {
  const [state, setState] = useState<{ url: string; turn: number; data?: T; error?: string } | null>(null);
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    if (!url) return;
    const stop = new AbortController();
    get<T>(url, stop.signal).then(
      (data) => setState({ url, turn, data }),
      (error: unknown) => { if (!stop.signal.aborted) setState({ url, turn, error: messageOf(error) }); },
    );
    return () => stop.abort();
  }, [url, turn]);
  const current = state?.url === url ? state : null;
  return {
    data: current?.data,
    error: current?.turn === turn ? current?.error : undefined,
    reload: useCallback(() => setTurn((t) => t + 1), []),
  };
}
