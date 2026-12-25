import { expect, test } from "vitest";
import type { MapData, MapNode } from "./api";
import { pathOf, sheet } from "./layout";
import { LIMIT, ProjectMap, combine, type MapView } from "./mapModel";

const view: MapView = { opened: [], closed: [], files: [], tests: false, services: true, state: "all" };
const node = (id: string, kind: string, file = "", extra: Partial<MapNode> = {}): MapNode =>
  ({ id, kind, name: id.split("::").at(-1)!, file: file || id, line: 1, certain: true, test: false, parent: null, state: "unknown", ...extra });

function project(folders: number, files: number, functions: number): MapData {
  const data: MapData = { nodes: [], edges: [] };
  for (let d = 0; d < folders; d++) for (let f = 0; f < files; f++) {
    const file = `pkg${d}/file${f}.py`;
    data.nodes.push(node(file, "file"));
    for (let i = 0; i < functions; i++) {
      data.nodes.push(node(`${file}::fn${i}`, "function", file, { weight: d + f + i, core: i === 0 }));
      data.edges.push({ from: `${file}::fn${i}`, to: `pkg0/file0.py::fn0`, kind: "calls", certain: i > 0 });
    }
  }
  return data;
}

test.each([[1, 5, 3], [4, 9, 6], [30, 10, 12], [120, 4, 3], [1, 300, 2]])("%i folders with %i files stay readable", (folders, files, functions) => {
  const map = new ProjectMap(project(folders, files, functions));
  for (const v of [view, { ...view, opened: ["pkg0/"], files: ["pkg0/file0.py"] }]) {
    const { boxes, roads } = map.draw(v);
    expect(boxes.filter((b) => !b.group).length).toBeLessThanOrEqual(LIMIT + 3);
    expect(new Set(boxes.map((b) => b.id)).size).toBe(boxes.length);
    const drawn = new Set(boxes.filter((b) => !b.group).map((b) => b.id));
    expect(roads.every((r) => drawn.has(r.from) && drawn.has(r.to) && r.from !== r.to)).toBe(true);
  }
});

test("a link is certain if one of its calls is certain", () => {
  const { roads } = new ProjectMap(project(2, 1, 2)).draw(view);
  expect(roads).toEqual([{ id: "pkg1/file0.py>pkg0/file0.py", from: "pkg1/file0.py", to: "pkg0/file0.py", certain: true }]);
});

test("opening a file shows its functions, closing a folder hides its files", () => {
  const map = new ProjectMap(project(2, 2, 3));
  expect(map.draw({ ...view, files: ["pkg0/file0.py"] }).boxes.filter((b) => b.parent === "pkg0/file0.py")).toHaveLength(3);
  expect(map.draw({ ...view, closed: ["pkg0/"] }).boxes.find((b) => b.id === "folder:pkg0/")).toMatchObject({ group: false, note: "2 files" });
});

test("plots never overlap and stay inside their district", () => {
  const { boxes, roads } = new ProjectMap(project(4, 7, 5)).draw({ ...view, files: ["pkg0/file0.py"] });
  const { places } = sheet({ boxes, roads }, { width: 1000, height: 650 });
  for (const a of boxes) {
    const p = places.get(a.id)!;
    if (a.parent) {
      const q = places.get(a.parent)!;
      expect(p.x >= 0 && p.y >= 20 && p.x + p.width <= q.width + 0.5 && p.y + p.height <= q.height + 0.5).toBe(true);
    }
    for (const b of boxes) {
      if (a.id >= b.id || a.parent !== b.parent) continue;
      const q = places.get(b.id)!;
      expect(p.x + p.width <= q.x + 0.5 || q.x + q.width <= p.x + 0.5 || p.y + p.height <= q.y + 0.5 || q.y + q.height <= p.y + 0.5).toBe(true);
    }
  }
});

test("combined state of a file", () => {
  expect(combine([])).toBe("unknown");
  expect(combine(["owned", "owned"])).toBe("owned");
  expect(combine(["owned", "unknown"])).toBe("practised");
  expect(combine(["seen", "unknown"])).toBe("seen");
});

test("search prefers exact names", () => {
  const map = new ProjectMap(project(1, 1, 12));
  expect(map.search("fn1")[0]!.name).toBe("fn1");
  expect(map.search("  ")).toEqual([]);
});

test("path has cut corners", () => {
  expect(pathOf([{ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 10, y: 10 }])).toBe("M0,0L5,0L10,5L10,10");
  expect(pathOf([{ x: 0, y: 0 }])).toBe("");
});
