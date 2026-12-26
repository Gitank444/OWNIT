import type { Atlas, Rect } from "./atlas";

export interface Point { x: number; y: number }

/**
 * Finds ways between boxes that never cross another box or a title, so a line cannot seem to start or end at the wrong place.
 * The ways run along a grid made from the edges and middles of all boxes. A middle is never free, so no box can hide between two crossings.
 */
export class Router {
  private readonly xs: number[];
  private readonly ys: number[];
  private readonly free: Uint8Array;
  private readonly tight: Uint8Array; // crossings right beside a box
  private readonly found = new Map<string, Map<string, Point[]>>();

  constructor(private readonly ends: Map<string, Rect>, walls: Rect[] = [], private readonly margin = 6.5, lanes?: { xs: number[]; ys: number[] }) {
    const all = [...ends.values(), ...walls];
    const lines = (pick: (r: Rect) => number[], extra: number[]) => {
      const sorted = [...all.flatMap(pick), ...extra].sort((a, b) => a - b);
      return sorted.filter((v, i) => i === 0 || v - sorted[i - 1]! > 0.6);
    };
    this.xs = lines((r) => [r.x - margin, r.x + r.width / 2, r.x + r.width + margin], lanes?.xs ?? []);
    this.ys = lines((r) => [r.y - margin, r.y + r.height / 2, r.y + r.height + margin], lanes?.ys ?? []);
    this.free = new Uint8Array(this.xs.length * this.ys.length).fill(1);
    this.tight = new Uint8Array(this.free.length);
    const near = margin + 1;
    for (const r of all) this.xs.forEach((x, i) => {
      if (x < r.x - near || x > r.x + r.width + near) return;
      this.ys.forEach((y, j) => {
        if (y < r.y - near || y > r.y + r.height + near) return;
        const at = j * this.xs.length + i;
        if (lanes) this.tight[at] = 1; // only where there is another way
        if (x > r.x - 1 && x < r.x + r.width + 1 && y > r.y - 1 && y < r.y + r.height + 1) this.free[at] = 0;
      });
    });
  }

  /** The way from the edge of one box to the edge of another one. Null if there is none. */
  route(from: string, to: string): Point[] | null {
    if (!this.found.has(from)) this.found.set(from, this.explore(from));
    return this.found.get(from)!.get(to) ?? null;
  }

  private doors(rect: Rect): { at: number; edge: Point; dir: number }[] {
    const cx = rect.x + rect.width / 2, cy = rect.y + rect.height / 2, m = this.margin;
    const near = (list: number[], v: number) => list.reduce((b, x, i) => (Math.abs(x - v) < Math.abs(list[b]! - v) ? i : b), 0);
    const door = (x: number, y: number, edge: Point, dir: number) => ({ at: near(this.ys, y) * this.xs.length + near(this.xs, x), edge, dir });
    return [
      door(cx, rect.y - m, { x: cx, y: rect.y }, 1), door(cx, rect.y + rect.height + m, { x: cx, y: rect.y + rect.height }, 1),
      door(rect.x - m, cy, { x: rect.x, y: cy }, 0), door(rect.x + rect.width + m, cy, { x: rect.x + rect.width, y: cy }, 0),
    ].filter((d) => this.free[d.at]);
  }

  /** Dijkstra over (crossing, direction). Turns cost extra, so lines stay calm, and so does running along a box, because it looks connected. One run finds the way to every box. */
  private explore(from: string): Map<string, Point[]> {
    const start = this.ends.get(from), result = new Map<string, Point[]>();
    if (!start) return result;
    const { xs, ys, free, tight } = this, w = xs.length, h = ys.length;
    const cost = new Float64Array(w * h * 2).fill(Infinity), back = new Int32Array(w * h * 2).fill(-1);
    const heap: [number, number][] = [];
    const push = (c: number, s: number) => {
      heap.push([c, s]);
      for (let i = heap.length - 1; i > 0;) { const p = (i - 1) >> 1; if (heap[p]![0] <= heap[i]![0]) break; [heap[p], heap[i]] = [heap[i]!, heap[p]!]; i = p; }
    };
    const pop = () => {
      const top = heap[0]!, end = heap.pop()!;
      if (heap.length > 0) { heap[0] = end; for (let i = 0; ;) { const l = 2 * i + 1; if (l >= heap.length) break; const m = l + 1 < heap.length && heap[l + 1]![0] < heap[l]![0] ? l + 1 : l; if (heap[i]![0] <= heap[m]![0]) break; [heap[m], heap[i]] = [heap[i]!, heap[m]!]; i = m; } }
      return top;
    };
    const doors = this.doors(start);
    for (const d of doors) { const s = d.at * 2 + d.dir; if (cost[s]! > 0) { cost[s] = 0; push(0, s); } }
    while (heap.length > 0) {
      const [c, s] = pop();
      if (c > cost[s]!) continue;
      const at = s >> 1, dir = s & 1, i = at % w, j = (at - i) / w;
      for (const [di, dj, way] of [[1, 0, 0], [-1, 0, 0], [0, 1, 1], [0, -1, 1]] as const) {
        const ni = i + di, nj = j + dj;
        if (ni < 0 || nj < 0 || ni >= w || nj >= h || !free[nj * w + ni]) continue;
        const next = (nj * w + ni) * 2 + way;
        const length = Math.abs(xs[ni]! - xs[i]!) + Math.abs(ys[nj]! - ys[j]!);
        const total = c + length * (tight[at] && tight[nj * w + ni] ? 2.2 : 1) + (way === dir ? 0 : 38);
        if (total < cost[next]! - 1e-9) { cost[next] = total; back[next] = s; push(total, next); }
      }
    }
    for (const [id, rect] of this.ends) {
      if (id === from) continue;
      let least = Infinity, last = -1, edge: Point | null = null;
      for (const d of this.doors(rect)) for (const dir of [0, 1]) {
        const c = cost[d.at * 2 + dir]! + (dir === d.dir ? 0 : 38);
        if (c < least) { least = c; last = d.at * 2 + dir; edge = d.edge; }
      }
      if (last < 0 || !edge) continue;
      const points: Point[] = [edge];
      let first = last;
      for (let s = last; s >= 0; s = back[s]!) { const at = s >> 1; points.push({ x: xs[at % w]!, y: ys[Math.floor(at / w)]! }); first = s; }
      points.push(doors.find((d) => d.at === first >> 1 && d.dir === (first & 1))!.edge);
      result.set(id, straighten(points.reverse()));
    }
    return result;
  }
}

/** Drop points in the middle of a straight line. */
export function straighten(points: Point[]): Point[] {
  return points.filter((p, i) => {
    const a = points[i - 1], b = points[i + 1];
    if (!a || !b) return true;
    return !((Math.abs(a.x - p.x) < 0.6 && Math.abs(p.x - b.x) < 0.6) || (Math.abs(a.y - p.y) < 0.6 && Math.abs(p.y - b.y) < 0.6));
  });
}

/** A line with round corners. */
export function curve(points: Point[], radius = 18): string {
  if (points.length < 2) return "";
  const r = (v: number) => Math.round(v * 10) / 10;
  let path = `M${r(points[0]!.x)},${r(points[0]!.y)}`;
  for (let i = 1; i < points.length - 1; i++) {
    const [a, b, c] = [points[i - 1]!, points[i]!, points[i + 1]!];
    const toward = (p: Point) => {
      const length = Math.hypot(p.x - b.x, p.y - b.y) || 1, part = Math.min(radius, length / 2) / length;
      return `${r(b.x + (p.x - b.x) * part)},${r(b.y + (p.y - b.y) * part)}`;
    };
    path += `L${toward(a)}Q${r(b.x)},${r(b.y)} ${toward(c)}`;
  }
  const end = points.at(-1)!;
  return `${path}L${r(end.x)},${r(end.y)}`;
}

/** Ways between islands through the water, and ways between files through the gaps. */
export function routers(atlas: Atlas): { sea: Router; land: Router } {
  const outside = new Map([...atlas.provinces].filter(([id]) => id.startsWith("pkg:")));
  // Lines between files may use the open water around each island.
  const lanes = { xs: atlas.islands.flatMap(({ rect: r }) => [r.x - 20, r.x + r.width + 20]), ys: atlas.islands.flatMap(({ rect: r }) => [r.y - 20, r.y + r.height + 20]) };
  const islands = new Map(atlas.islands.map((p) => [p.island.id, p.rect]));
  return {
    sea: new Router(new Map([...islands, ...outside]), [], 27),
    land: new Router(atlas.provinces, atlas.islands.flatMap((p) => (p.island.folded ? [] : [p.title, ...(p.note ? [p.note] : [])])), 6.5, lanes),
  };
}
