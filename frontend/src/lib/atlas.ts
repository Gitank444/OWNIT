import type { Detail, Drawing, Island, MapView, ProjectMap, Province } from "./mapModel";

export interface Rect { x: number; y: number; width: number; height: number }
export interface Placed { island: Island; rect: Rect; coast: string; title: Rect; note: Rect | null }
export interface Atlas { width: number; height: number; islands: Placed[]; provinces: Map<string, Rect> }

export const FONT = 15.5; // file names; the smaller line below is 13
export const SMALLEST = 13;
export const READABLE = 12; // no text on the map is smaller than this at the start
const SEA = 58; // water between two islands
const GAP = 13; // between provinces: lines run here
const PAD = 22; // land around the provinces, so the coast never cuts one
const HEAD = 52;
const HEIGHT = 74;

const wide = (text: string, size: number) => text.length * size * 0.545;
const provinceWidth = (p: Province) => Math.min(270, Math.max(132, 36 + Math.max(wide(p.label, FONT), wide(p.sub ?? "", SMALLEST)) + (p.counted ? 30 : 0)));
const noteOf = (island: Island) => (island.core > 0 ? `${island.owned} of ${island.core} owned` : "");
const titleWidth = (island: Island) => wide(island.name, 21) * 1.02;

interface Shape { width: number; height: number; place: (x: number, y: number, width: number, height: number, out: Map<string, Rect>, lands: Map<string, Rect>) => void }

/** Provinces in rows. Every row is stretched to the same width. */
export function rows(widths: number[], width: number): number[][] {
  const lines: number[][] = [[]];
  let used = 0;
  widths.forEach((w, i) => {
    if (used > 0 && used + w > width + 0.5) { lines.push([]); used = 0; }
    lines.at(-1)!.push(i);
    used += w + GAP;
  });
  return lines.filter((l) => l.length > 0);
}

function islandShapes(island: Island): Shape[] {
  const { provinces } = island;
  const widths = provinces.map(provinceWidth);
  if (island.folded) {
    const width = Math.max(182, widths[0]! + 12), height = 78; // room for a name in Break it
    return [{ width, height, place: (x, y, w, h, out, lands) => {
      const rect = { x: x + (w - width) / 2, y: y + (h - height) / 2, width, height };
      lands.set(island.id, rect);
      out.set(provinces[0]!.id, { x: rect.x + 5, y: rect.y + 5, width: rect.width - 10, height: rect.height - 10 });
    } }];
  }
  const least = Math.max(...widths, 150);
  const total = widths.reduce((s, w) => s + w + GAP, -GAP);
  const head = titleWidth(island) + (noteOf(island) ? wide(noteOf(island), 14) + 24 : 0);
  const found = new Map<number, Shape>();
  for (let columns = Math.min(5, provinces.length); columns >= 1; columns--) {
    const inner = Math.max(least, total / columns + (columns < provinces.length ? 30 : 0), Math.min(head, 330));
    const lines = rows(widths, inner);
    const tight = Math.max(Math.min(head, 330), least, ...lines.map((l) => l.reduce((s, i) => s + widths[i]! + GAP, -GAP)));
    const height = HEAD + PAD + lines.length * (HEIGHT + GAP) - GAP;
    if (found.has(lines.length)) continue;
    found.set(lines.length, { width: tight + 2 * PAD, height, place: (x, y, w, h, out, lands) => {
      // Use some of the free water, but keep the islands different in size.
      const width = Math.min(w, (tight + 2 * PAD) * 1.32), tall = Math.min(h, height + lines.length * 16);
      const spare = { x: w - width, y: h - tall };
      const rect = { x: x + spare.x * seeded(island.id, 1), y: y + spare.y * seeded(island.id, 2), width, height: tall };
      lands.set(island.id, rect);
      const cell = (tall - HEAD - PAD - GAP * (lines.length - 1)) / lines.length;
      lines.forEach((line, row) => {
        const natural = line.reduce((s, i) => s + widths[i]!, 0), room = width - 2 * PAD - GAP * (line.length - 1);
        let left = rect.x + PAD;
        for (const i of line) {
          const share = (widths[i]! / natural) * room;
          out.set(provinces[i]!.id, { x: left, y: rect.y + HEAD + row * (cell + GAP), width: share, height: cell });
          left += share + GAP;
        }
      });
    } });
  }
  return [...found.values()];
}

/** A number from 0 to 1 that is always the same for the same name. */
export function seeded(name: string, turn = 0): number {
  let h = 2166136261 ^ turn;
  for (let i = 0; i < name.length; i++) h = Math.imul(h ^ name.charCodeAt(i), 16777619);
  h = Math.imul(h ^ (h >>> 15), 2246822507);
  return ((h ^ (h >>> 13)) >>> 0) / 4294967296;
}

/** Keep only shapes that are not beaten in both directions, and not too many. */
function best(shapes: Shape[], most = 14): Shape[] {
  const sorted = [...shapes].sort((a, b) => a.width - b.width || a.height - b.height);
  const front: Shape[] = [];
  for (const shape of sorted) if (front.length === 0 || shape.height < front.at(-1)!.height - 0.5) front.push(shape);
  if (front.length <= most) return front;
  return Array.from({ length: most }, (_, i) => front[Math.round((i * (front.length - 1)) / (most - 1))]!);
}

function beside(a: Shape, b: Shape): Shape {
  const natural = a.width + b.width;
  return { width: natural + SEA, height: Math.max(a.height, b.height), place: (x, y, w, h, out, lands) => {
    const first = ((w - SEA) * a.width) / natural;
    a.place(x, y, first, h, out, lands);
    b.place(x + first + SEA, y, w - SEA - first, h, out, lands);
  } };
}
function above(a: Shape, b: Shape): Shape {
  const natural = a.height + b.height;
  return { width: Math.max(a.width, b.width), height: natural + SEA, place: (x, y, w, h, out, lands) => {
    const first = ((h - SEA) * a.height) / natural;
    a.place(x, y, w, first, out, lands);
    b.place(x, y + first + SEA, w, h - SEA - first, out, lands);
  } };
}

/** All good ways to put the islands next to and below each other, in their order. */
function arrange(parts: Shape[][]): Shape[] {
  const n = parts.length;
  const memo: Shape[][][] = parts.map((p, i) => Array.from({ length: n }, (_, j) => (i === j ? best(p) : [])));
  for (let size = 2; size <= n; size++) for (let i = 0; i + size <= n; i++) {
    const j = i + size - 1;
    const found: Shape[] = [];
    // With many islands only cuts near the middle and the ends are tried, which is much faster and hardly worse.
    for (let cut = i; cut < j; cut++) {
      if (size > 9 && cut > i && cut < j - 1 && Math.abs(cut - (i + j - 1) / 2) > 2) continue;
      for (const a of memo[i]![cut]!) for (const b of memo[cut + 1]![j]!) found.push(beside(a, b), above(a, b));
    }
    memo[i]![j] = best(found, size === n ? 40 : 14);
  }
  return memo[0]![n - 1]!;
}

const MARGIN = 30; // shallow water around everything

function serviceShape(services: Province[]): Shape {
  const widths = services.map((s) => Math.max(116, 70 + Math.max(wide(s.label, FONT), wide(s.sub ?? "", SMALLEST))));
  return { width: widths.reduce((s, w) => s + w + 18, -18), height: 50, place: (x, y, w, h, out) => {
    let left = x + (w - widths.reduce((s, v) => s + v + 18, -18)) / 2;
    services.forEach((s, i) => { out.set(s.id, { x: left, y: y + (h - 50) / 2, width: widths[i]!, height: 50 }); left += widths[i]! + 18; });
  } };
}

/** Put a drawing on a sheet that suits the screen. */
export function place(drawing: Drawing, screen: { width: number; height: number }): Atlas {
  const parts = drawing.islands.map(islandShapes);
  const main = arrange(parts);
  const options = drawing.services.length > 0 ? main.map((m) => above(m, serviceShape(drawing.services))) : main;
  const zoom = (s: Shape) => Math.min(screen.width / (s.width + 2 * MARGIN), screen.height / (s.height + 2 * MARGIN));
  const finish = (shape: Shape): Atlas => {
    // Fill the screen shape, but do not tear small maps apart.
    const width = Math.max(shape.width, Math.min(shape.width * 1.25, (shape.height + 2 * MARGIN) * (screen.width / screen.height) - 2 * MARGIN));
    const height = Math.max(shape.height, Math.min(shape.height * 1.2, (width + 2 * MARGIN) * (screen.height / screen.width) - 2 * MARGIN));
    const provinces = new Map<string, Rect>(), lands = new Map<string, Rect>();
    shape.place(MARGIN, MARGIN, width, height, provinces, lands);
    return { width: width + 2 * MARGIN, height: height + 2 * MARGIN, provinces, islands: drawing.islands.map((island) => ({ island, ...land(island, lands.get(island.id)!) })) };
  };
  const ranked = [...options].sort((a, b) => zoom(b) - zoom(a));
  // Among layouts that are nearly as good, take one where neighbours differ in colour.
  const good = ranked.filter((s) => zoom(s) >= Math.min(zoom(ranked[0]!), 1.1) * 0.9).slice(0, 12).map(finish);
  return good.find((a) => !twins(a)) ?? good[0]!;
}

/** Are there neighbours with the same colour? */
export function twins({ islands }: Atlas): boolean {
  return islands.some((a, i) => islands.slice(i + 1).some((b) => a.island.hue === b.island.hue && a.island.hue !== "none"
    && Math.max(a.rect.x - b.rect.x - b.rect.width, b.rect.x - a.rect.x - a.rect.width) < SEA * 1.7
    && Math.max(a.rect.y - b.rect.y - b.rect.height, b.rect.y - a.rect.y - a.rect.height) < SEA * 1.7));
}

function land(island: Island, rect: Rect): Omit<Placed, "island"> {
  const note = noteOf(island);
  const room = rect.width - 2 * PAD;
  const noteWidth = note ? wide(note, 14) : 0;
  const title = { x: rect.x + PAD + 4, y: rect.y + 15, width: Math.min(titleWidth(island), room - 8), height: 28 };
  const fits = note && title.width + noteWidth + 18 < room;
  return { rect, coast: coast(rect, island.id), title, note: fits ? { x: rect.x + rect.width - PAD - noteWidth - 4, y: title.y, width: noteWidth + 4, height: 28 } : null };
}

/** An uneven coastline around a box. It leaves the box by at most a few pixels, in both directions. */
export function coast({ x, y, width: w, height: h }: Rect, name: string): string {
  const points: [number, number][] = [];
  const phase = seeded(name) * 6.28;
  const wave = () => { const t = points.length; return Math.sin(t * 1.7 + phase) * 4.6 + Math.sin(t * 3.9 + phase * 2) * 3.4; };
  const push = (px: number, py: number, nx: number, ny: number) => { const k = wave(); points.push([px + nx * k, py + ny * k]); };
  const corner = Math.min(44, w / 3, h / 3), cut = corner * 0.2;
  const along = Math.max(2, Math.round((w - 2 * corner) / 44)), down = Math.max(1, Math.round((h - 2 * corner) / 44));
  for (let i = 0; i <= along; i++) push(x + corner + ((w - 2 * corner) * i) / along, y, 0, 1);
  push(x + w - cut, y + cut, 0.4, 0.4);
  for (let i = 0; i <= down; i++) push(x + w, y + corner + ((h - 2 * corner) * i) / down, 1, 0);
  push(x + w - cut, y + h - cut, 0.4, 0.4);
  for (let i = along; i >= 0; i--) push(x + corner + ((w - 2 * corner) * i) / along, y + h, 0, 1);
  push(x + cut, y + h - cut, 0.4, 0.4);
  for (let i = down; i >= 0; i--) push(x, y + corner + ((h - 2 * corner) * i) / down, 1, 0);
  push(x + cut, y + cut, 0.4, 0.4);
  const n = points.length, r = (v: number) => Math.round(v * 10) / 10;
  let path = "";
  for (let i = 0; i < n; i++) {
    const [a, b, c, d] = [points[(i - 1 + n) % n]!, points[i]!, points[(i + 1) % n]!, points[(i + 2) % n]!];
    if (i === 0) path = `M${r(b[0])},${r(b[1])}`;
    path += `C${r(b[0] + (c[0] - a[0]) / 6)},${r(b[1] + (c[1] - a[1]) / 6)} ${r(c[0] - (d[0] - b[0]) / 6)},${r(c[1] - (d[1] - b[1]) / 6)} ${r(c[0])},${r(c[1])}`;
  }
  return `${path}Z`;
}

const DETAILS: Detail[] = [[40, 16], [34, 15], [28, 14], [24, 13], [20, 12], [17, 11], [14, 10], [12, 9], [10, 8], [8, 14], [5, 12], [3, 10], [2, 8], [6, 6], [5, 5], [4, 4], [3, 3], [2, 2]].map(([files, folders]) => ({ files: files!, folders: folders! }));

/** Show as much as fits with readable text. What does not fit is folded, never shrunk. */
export function chart(map: ProjectMap, view: MapView, screen: { width: number; height: number }): { drawing: Drawing; atlas: Atlas } {
  let last: { drawing: Drawing; atlas: Atlas } | null = null;
  let before = "";
  for (const detail of DETAILS) {
    const drawing = map.draw(view, detail);
    const same = drawing.islands.map((i) => i.provinces.length + (i.folded ? "f" : "")).join();
    if (same === before) continue;
    before = same;
    const atlas = place(drawing, screen);
    last = { drawing, atlas };
    if (startZoom(atlas, screen, true) * SMALLEST >= READABLE) return last;
  }
  return last!;
}

/** The zoom at the start: everything visible, but never with unreadable text. */
export function startZoom(atlas: Atlas, screen: { width: number; height: number }, raw = false): number {
  const fit = Math.min(screen.width / atlas.width, screen.height / atlas.height, 1.35);
  return raw ? fit : Math.max(fit, READABLE / SMALLEST);
}

/** One column for phones: the page scrolls, nothing shrinks. */
export function column(map: ProjectMap, view: MapView, width: number): { drawing: Drawing; atlas: Atlas } {
  const drawing = map.draw(view, { files: 60, folders: 30 });
  const provinces = new Map<string, Rect>(), islands: Placed[] = [];
  let y = 22;
  const put = (shape: Shape, island?: Island) => {
    const lands = new Map<string, Rect>();
    const w = island?.folded ? Math.min(width - 44, shape.width * 1.2) : width - 44;
    const left = island?.folded ? 22 + (width - 44 - w) * (islands.length % 2 ? 0.8 : 0.2) : 22;
    shape.place(left, y, w, shape.height, provinces, lands);
    if (island) islands.push({ island, ...land(island, lands.get(island.id)!) });
    y += shape.height + 44;
  };
  for (const island of drawing.islands) {
    const shapes = islandShapes(island).sort((a, b) => a.height - b.height);
    put(shapes.find((s) => s.width <= width - 44) ?? shapes.at(-1)!, island);
  }
  for (const service of drawing.services) put(serviceShape([service]));
  return { drawing, atlas: { width, height: y, provinces, islands } };
}
