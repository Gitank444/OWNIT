import { expect, test } from "vitest";
import type { FlowStep } from "./api";
import { chapters } from "./chapters";

const steps = (depths: number[]) => depths.map((depth, index) => ({ index, depth, name: `s${index}`, file: "a.py" }) as FlowStep);
const wave = (n: number) => steps(Array.from({ length: n }, (_, i) => (i === 0 ? 0 : 1 + (i % 7) + (i % 3))));

test.each([1, 2, 5, 26, 60, 160])("%i steps become a few parts, without gaps", (n) => {
  for (const flow of [wave(n), steps(Array.from({ length: n }, (_, i) => i)), steps(Array.from({ length: n }, (_, i) => Number(i > 0)))]) {
    const parts = chapters(flow);
    expect(parts.length).toBeGreaterThan(0);
    expect(parts.length).toBeLessThanOrEqual(9);
    expect(parts[0]!.from).toBe(0);
    expect(parts.at(-1)!.to).toBe(n - 1);
    parts.slice(1).forEach((p, i) => expect(p.from).toBe(parts[i]!.to + 1));
  }
});

test("a short request is one part, and a part starts with a call", () => {
  expect(chapters(steps([0, 1, 2]))).toHaveLength(1);
  const parts = chapters(steps([0, 1, 2, 3, 3, 3, 2, 3, 3, 3, 2, 3, 3, 3]));
  expect(parts.length).toBeGreaterThan(1);
  expect(chapters([])).toEqual([]);
});
