import { expect, test } from "vitest";
import type { MapData, MapNode } from "./api";
import { READABLE, SMALLEST, chart, coast, column, startZoom, twins, type Atlas, type Rect } from "./atlas";
import { ProjectMap, combine, type MapView } from "./mapModel";
import { Router, curve, routers, straighten, type Point } from "./routes";

const view: MapView = { opened: [], tests: false, services: true };
const node = (id: string, kind: string, file = "", extra: Partial<MapNode> = {}): MapNode =>
  ({ id, kind, name: id.split("::").at(-1)!, file: file || id, line: 1, certain: true, test: false, parent: null, state: "unknown", ...extra });

function project(folders: number, files: number, functions: number, long = ""): ProjectMap {
  const data: MapData = { nodes: [node("pkg:redis", "package", "", { service: "database" })], edges: [] };
  for (let d = 0; d < folders; d++) for (let f = 0; f < files; f++) {
    const file = `${folders === 1 && files < 3 ? "" : `pkg${d}${long}/`}file${f}${long}.py`;
    data.nodes.push(node(file, "file"));
    for (let i = 0; i < functions; i++) {
      data.nodes.push(node(`${file}::fn${i}`, "function", file, { weight: d + f + i, core: i === 0 }));
      data.edges.push({ from: `${file}::fn${i}`, to: `${data.nodes[1]!.id}::fn0`, kind: "calls", certain: i > 0 });
    }
  }
  return new ProjectMap(data);
}

const SIZES = [{ width: 1068, height: 750 }, { width: 660, height: 750 }];
const PROJECTS: [string, ProjectMap][] = [
  ["one file", project(1, 1, 1)], ["one folder", project(1, 5, 3)], ["two files, no folder", project(1, 2, 2)], ["6 folders", project(6, 3, 4)], ["40 boxes", project(5, 8, 3)],
  ["30 folders", project(30, 10, 12)], ["120 folders", project(120, 4, 3)], ["300 files", project(1, 300, 2)], ["long names", project(7, 3, 2, "_with_a_really_long_name_that_goes_on")], ["empty files", project(4, 3, 0)],
];
const inside = (a: Rect, b: Rect, by: number) => a.x >= b.x + by && a.y >= b.y + by && a.x + a.width <= b.x + b.width - by && a.y + a.height <= b.y + b.height - by;
const apart = (a: Rect, b: Rect, by: number) => a.x + a.width + by <= b.x || b.x + b.width + by <= a.x || a.y + a.height + by <= b.y || b.y + b.height + by <= a.y;
const numbers = (path: string) => [...path.matchAll(/(-?[\d.]+),(-?[\d.]+)/g)].map((m) => ({ x: Number(m[1]), y: Number(m[2]) }));

function check(atlas: Atlas, water: number) {
  const { islands, provinces } = atlas;
  islands.forEach((a, i) => {
    expect(inside(a.rect, { x: 0, y: 0, width: atlas.width, height: atlas.height }, 8)).toBe(true);
    for (const b of islands.slice(i + 1)) expect(apart(a.rect, b.rect, water)).toBe(true);
    const rects = a.island.provinces.map((p) => provinces.get(p.id)!);
    rects.forEach((r, j) => {
      expect(inside(r, a.rect, 4.9)).toBe(true);
      for (const s of rects.slice(j + 1)) expect(apart(r, s, 6)).toBe(true);
      if (a.island.folded) return;
      // The coast stays clear of every province.
      for (const p of numbers(a.coast)) expect(p.x > r.x - 8 && p.x < r.x + r.width + 8 && p.y > r.y - 8 && p.y < r.y + r.height + 8).toBe(false);
      expect(apart(r, a.title, 2)).toBe(true);
    });
  });
}

test.each(PROJECTS)("%s: nothing overlaps and text is readable", (_name, map) => {
  for (const screen of SIZES) for (const v of [view, { ...view, tests: true, need: [map.files.at(-1)!.id] }]) {
    const { drawing, atlas } = chart(map, v, screen);
    check(atlas, 50);
    expect(startZoom(atlas, screen) * SMALLEST).toBeGreaterThanOrEqual(READABLE - 0.001);
    expect(atlas.width * startZoom(atlas, screen)).toBeLessThanOrEqual(screen.width * 1.01); // all of it is visible at the start
    expect(atlas.height * startZoom(atlas, screen)).toBeLessThanOrEqual(screen.height * 1.01);
    for (const file of map.files) if (!map.hollow(file)) expect(drawing.home.has(file.id)).toBe(true); // nothing is lost silently
  }
  check(column(map, view, 390).atlas, 40);
});

test("the same project gives the same map, and a colour belongs to a folder", () => {
  const screen = SIZES[0]!;
  const draw = () => chart(project(6, 3, 4), view, screen);
  expect(draw().atlas.islands).toEqual(draw().atlas.islands);
  const wide = new Map(draw().drawing.islands.map((i) => [i.name, i.hue])), small = column(project(6, 3, 4), view, 390).drawing.islands;
  for (const island of small) expect(island.hue).toBe(wide.get(island.name));
  expect(twins(draw().atlas)).toBe(false);
});

test("lines keep away from other boxes and from titles", () => {
  for (const [, map] of PROJECTS.slice(1, 6)) {
    const { atlas } = chart(map, view, SIZES[0]!);
    const { land, sea } = routers(atlas);
    const crosses = (points: Point[], r: Rect) => points.slice(1).some((b, i) => {
      const a = points[i]!;
      return Math.max(a.x, b.x) > r.x + 0.5 && Math.min(a.x, b.x) < r.x + r.width - 0.5 && Math.max(a.y, b.y) > r.y + 0.5 && Math.min(a.y, b.y) < r.y + r.height - 0.5;
    });
    const ids = [...atlas.provinces.keys()];
    for (const from of ids.slice(0, 4)) for (const to of ids) {
      if (from === to) continue;
      const way = land.route(from, to)!;
      expect(way.length).toBeGreaterThan(1);
      const onEdge = (p: Point, r: Rect) => [r.x, r.x + r.width].some((x) => Math.abs(p.x - x) < 0.01) || [r.y, r.y + r.height].some((y) => Math.abs(p.y - y) < 0.01);
      expect(onEdge(way[0]!, atlas.provinces.get(from)!) && onEdge(way.at(-1)!, atlas.provinces.get(to)!)).toBe(true);
      for (const [id, rect] of atlas.provinces) expect(crosses(way, rect) && ![from, to].includes(id)).toBe(false);
      for (const { island, title } of atlas.islands) if (!island.folded) expect(crosses(way, title)).toBe(false);
    }
    const lands = atlas.islands.map((i) => i.island.id);
    for (const to of lands.slice(1)) {
      const way = sea.route(lands[0]!, to)!;
      for (const { island, rect } of atlas.islands) expect(crosses(way, rect) && ![lands[0], to].includes(island.id)).toBe(false);
    }
  }
});

test("a link is certain if one of its calls is certain", () => {
  const { drawing } = chart(project(2, 1, 2), view, SIZES[0]!);
  expect(drawing.links).toEqual([{ from: "pkg1/file0.py", to: "pkg0/file0.py", certain: true, count: 2 }]);
});

test("folded folders are counted with correct grammar", () => {
  const names = (n: number) => project(n, 2, 2).draw(view, { files: 4, folders: 4 }).islands.at(-1)!.name;
  expect(names(5)).toBe("2 more folders");
  expect(names(4)).not.toMatch(/more/);
  const one = project(5, 2, 2).draw({ ...view, opened: ["pkg0/"] }, { files: 4, folders: 4 }).islands.at(-1)!;
  expect(one.name).toBe("1 more folder");
});

test("opening a folder shows all its files, and a needed file is always there", () => {
  const map = project(3, 12, 2);
  expect(map.draw({ ...view, opened: ["pkg0/"] }, { files: 4, folders: 3 }).islands.find((i) => i.id === "folder:pkg0/")!.provinces).toHaveLength(12);
  expect(map.draw({ ...view, need: ["pkg0/file0.py::fn1"] }, { files: 2, folders: 2 }).home.get("pkg0/file0.py")).toBe("pkg0/file0.py");
});

test("combined state of a file", () => {
  expect(combine([])).toBe("unknown");
  expect(combine(["owned", "owned"])).toBe("owned");
  expect(combine(["owned", "unknown"])).toBe("practised");
  expect(combine(["seen", "unknown"])).toBe("seen");
});

test("search prefers exact names", () => {
  const map = project(1, 1, 12);
  expect(map.search("fn1")[0]!.name).toBe("fn1");
  expect(map.search("  ")).toEqual([]);
});

test("coast is closed, and a line has round corners", () => {
  expect(coast({ x: 0, y: 0, width: 300, height: 200 }, "a")).toMatch(/^M.*Z$/);
  expect(coast({ x: 0, y: 0, width: 300, height: 200 }, "a")).not.toBe(coast({ x: 0, y: 0, width: 300, height: 200 }, "b"));
  expect(curve([{ x: 0, y: 0 }, { x: 40, y: 0 }, { x: 40, y: 40 }], 10)).toBe("M0,0L30,0Q40,0 40,10L40,40");
  expect(curve([{ x: 0, y: 0 }])).toBe("");
  expect(straighten([{ x: 0, y: 0 }, { x: 5, y: 0 }, { x: 9, y: 0 }])).toHaveLength(2);
});

test("a long line prefers open water to running along other files", () => {
  const ends = new Map<string, Rect>([["a", { x: 0, y: 0, width: 100, height: 60 }], ["between", { x: 0, y: 73, width: 100, height: 300 }], ["b", { x: 0, y: 386, width: 100, height: 60 }]]);
  const way = new Router(ends, [], 6.5, { xs: [-20, 120], ys: [] }).route("a", "b")!;
  const beside = way.slice(1).some((p, i) => p.x === way[i]!.x && Math.abs(p.y - way[i]!.y) > 100 && p.x > -10 && p.x < 110);
  expect(beside).toBe(false);
});
