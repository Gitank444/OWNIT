import type { FlowStep } from "./api";

/** A part of a long request: the steps from `from` up to and including `to`. */
export interface Chapter { from: number; to: number; title: string; file: string }

const MOST = 9;

/**
 * Split a request into a few parts that can be skipped or opened. A part is one call with everything it leads to.
 * Big parts are split further, and small neighbours are joined, so that a long request stays easy to follow.
 */
export function chapters(steps: FlowStep[]): Chapter[] {
  if (steps.length === 0) return [];
  const end = (i: number) => { let j = i; while (j + 1 < steps.length && steps[j + 1]!.depth > steps[i]!.depth) j++; return j; };
  let parts: { from: number; to: number }[] = [{ from: 0, to: steps.length - 1 }];
  const most = Math.max(8, Math.ceil(steps.length / 6));
  for (let round = 0; round < 12; round++) {
    const big = parts.filter((p) => p.to - p.from + 1 > most && end(p.from) >= p.from + 1 && steps[p.from + 1]).sort((a, b) => b.to - b.from - (a.to - a.from))[0];
    if (!big) break;
    // The first step stays with its first call. Later calls on the same level start parts of their own.
    const level = steps[big.from + 1]!.depth;
    const starts = [big.from];
    let calls = 0;
    for (let i = big.from + 1; i <= big.to; i++) if (steps[i]!.depth <= level && calls++ > 0) starts.push(i);
    const split = starts.length > 1 ? starts : [big.from, big.from + 1]; // one long call: go one level deeper
    parts = parts.flatMap((p) => (p === big ? split.map((from, i) => ({ from, to: (split[i + 1] ?? big.to + 1) - 1 })) : [p]));
  }
  // Join the smallest neighbours until there are only a few.
  const size = (p: { from: number; to: number }) => p.to - p.from + 1;
  while (parts.length > 1) {
    const pairs = parts.slice(1).map((p, i) => ({ i, size: size(p) + size(parts[i]!) })).sort((a, b) => a.size - b.size);
    if (parts.length <= MOST && (pairs[0]!.size > 4 || steps.length < 8)) break;
    const { i } = pairs[0]!;
    parts.splice(i, 2, { from: parts[i]!.from, to: parts[i + 1]!.to });
  }
  return parts.map((p) => ({ ...p, title: steps[p.from]!.name, file: steps[p.from]!.file }));
}
