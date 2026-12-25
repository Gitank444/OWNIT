import type { MapData, MapNode, State } from "./api";

/** One thing drawn on the map. Groups contain other boxes. */
export interface Box {
  id: string; label: string; kind: string; group: boolean; parent?: string; level: "folder" | "file" | "item";
  state: State; counted: boolean; note?: string; title?: string; last?: boolean;
  weight?: number; // more important files get more land
}
export interface Road { id: string; from: string; to: string; certain: boolean }
export interface Drawing { boxes: Box[]; roads: Road[] }

export interface MapView { opened: string[]; closed: string[]; files: string[]; tests: boolean; services: boolean; state: State | "all" }

export const LIMIT = 40;
const REST = "rest:";
const LINKS = new Set(["calls", "imports", "handles", "depends", "references"]);

/** A file or folder is as far along as its core functions together. */
export function combine(states: State[]): State {
  if (states.length === 0) return "unknown";
  if (states.every((s) => s === "owned")) return "owned";
  if (states.some((s) => s === "owned" || s === "practised")) return "practised";
  return states.some((s) => s === "seen") ? "seen" : "unknown";
}

export class ProjectMap {
  readonly byId: Map<string, MapNode>;
  readonly files: MapNode[];
  private readonly inFile = new Map<string, MapNode[]>();
  private readonly weights = new Map<string, number>();

  constructor(readonly data: MapData) {
    this.byId = new Map(data.nodes.map((n) => [n.id, n]));
    this.files = data.nodes.filter((n) => n.kind === "file");
    for (const node of data.nodes) {
      if (!node.file || node.kind === "file" || node.kind === "folder") continue;
      const list = this.inFile.get(node.file) ?? [];
      list.push(node);
      this.inFile.set(node.file, list);
      this.weights.set(node.file, (this.weights.get(node.file) ?? 0) + (node.weight ?? 0));
    }
  }

  folderOf(file: string): string {
    const cut = file.lastIndexOf("/");
    return cut < 0 ? "" : file.slice(0, cut + 1);
  }

  /** What appears inside an open file: functions and methods, most important first. */
  items(file: string): MapNode[] {
    return (this.inFile.get(file) ?? [])
      .filter((n) => n.kind === "function" || n.kind === "graph")
      .sort((a, b) => (b.weight ?? 0) - (a.weight ?? 0) || a.line - b.line);
  }

  states(file: string): State[] {
    return this.items(file).filter((n) => n.core).map((n) => n.state);
  }

  /** An empty __init__.py says nothing on the map. The list still shows it. */
  hollow(file: MapNode): boolean {
    return file.id.endsWith("__init__.py") && this.items(file.id).length === 0;
  }

  weight(file: string): number {
    return this.weights.get(file) ?? 0;
  }

  draw(view: MapView): Drawing {
    const files = this.files.filter((f) => (view.tests || !f.test) && !this.hollow(f)
      && (view.state === "all" || this.items(f.id).some((n) => n.core && n.state === view.state)));
    const folders = new Map<string, MapNode[]>();
    for (const file of files) {
      const folder = this.folderOf(file.id);
      folders.set(folder, [...(folders.get(folder) ?? []), file]);
    }
    const heavy = (list: MapNode[]) => list.reduce((sum, f) => sum + this.weight(f.id), 0);
    const recent = [...view.opened].reverse();
    const rank = (id: string) => (recent.includes(id) ? recent.indexOf(id) : 1000);
    const order = [...folders].sort(([a, x], [b, y]) => rank(a) - rank(b) || heavy(y) - heavy(x));

    const boxes: Box[] = [];
    const home = new Map<string, string>(); // node id -> the box that stands for it
    const services = view.services ? this.data.nodes.filter((n) => n.kind === "package" && n.service).slice(0, 6) : [];
    let left = LIMIT - services.length;
    const openFiles = view.files.filter((f) => files.some((x) => x.id === f));
    for (const file of openFiles) left -= Math.min(this.items(file).length, 14);
    const own = (file: string, box: string) => {
      home.set(file, box);
      for (const node of this.inFile.get(file) ?? []) if (!home.has(node.id)) home.set(node.id, box);
    };

    order.forEach(([folder, list], position) => {
      const later = order.length - position - 1;
      const mustOpen = view.opened.includes(folder) || list.some((f) => openFiles.includes(f.id));
      const fits = Math.min(list.length, 12) + Math.min(later, 12) <= left;
      const id = `folder:${folder}`;
      if (left <= 1 && !mustOpen) {
        const rest = `${REST}folders`;
        const existing = boxes.find((b) => b.id === rest);
        if (existing) existing.label = `${Number.parseInt(existing.label, 10) + 1} more folders`;
        else boxes.push({ id: rest, label: "1 more folders", kind: "rest", group: false, level: "item", state: "unknown", counted: false });
        list.forEach((f) => own(f.id, rest));
        return;
      }
      const states = list.flatMap((f) => this.states(f.id));
      if ((!fits && !mustOpen) || view.closed.includes(folder)) {
        boxes.push({
          id, label: folder || "(top folder)", kind: "folder", group: false, level: "item", state: combine(states),
          counted: states.length > 0, note: `${list.length} ${list.length === 1 ? "file" : "files"}`,
        });
        list.forEach((f) => own(f.id, id));
        left -= 1;
        return;
      }
      boxes.push({ id, label: folder || "(top folder)", kind: "folder", group: true, level: "folder", state: combine(states), counted: states.length > 0 });
      const sorted = [...list].sort((a, b) => Number(openFiles.includes(b.id)) - Number(openFiles.includes(a.id))
        || this.weight(b.id) - this.weight(a.id) || a.id.localeCompare(b.id));
      const shown = sorted.length > 13 ? sorted.slice(0, 12) : sorted;
      for (const file of shown) this.file(file, id, openFiles.includes(file.id), boxes, home, own);
      if (shown.length < sorted.length) {
        const rest = `${REST}${folder}`;
        boxes.push({ id: rest, label: `${sorted.length - shown.length} more files`, kind: "rest", group: false, parent: id, level: "item", state: "unknown", counted: false });
        sorted.slice(12).forEach((f) => own(f.id, rest));
      }
      left -= shown.length;
    });
    for (const service of services) {
      boxes.push({ id: service.id, label: service.name, kind: "package", group: false, level: "item", state: "unknown", counted: false, note: service.service });
      home.set(service.id, service.id);
    }
    return { boxes, roads: this.roads(home, new Set(boxes.filter((b) => !b.group).map((b) => b.id))) };
  }

  private file(file: MapNode, parent: string, open: boolean, boxes: Box[], home: Map<string, string>, own: (f: string, b: string) => void) {
    const states = this.states(file.id);
    const name = file.id.slice(this.folderOf(file.id).length);
    const routes = (this.inFile.get(file.id) ?? []).filter((n) => n.kind === "endpoint").length;
    const base = { id: file.id, label: name, kind: "file", parent, state: combine(states), counted: states.length > 0, title: file.id, weight: this.weight(file.id) };
    const items = this.items(file.id);
    if (!open || items.length === 0) {
      boxes.push({ ...base, group: false, level: "item", note: routes ? `${routes} ${routes === 1 ? "route" : "routes"}` : undefined });
      own(file.id, file.id);
      return;
    }
    boxes.push({ ...base, group: true, level: "file" });
    const shown = items.length > 14 ? items.slice(0, 13) : items;
    for (const item of shown) {
      boxes.push({ id: item.id, label: item.name, kind: item.kind, group: false, parent: file.id, level: "item", state: item.state, counted: Boolean(item.core) });
      home.set(item.id, item.id);
    }
    if (shown.length < items.length) {
      const rest = `${REST}${file.id}`;
      boxes.push({ id: rest, label: `${items.length - shown.length} more`, kind: "rest", group: false, parent: file.id, level: "item", state: "unknown", counted: false });
      items.slice(13).forEach((i) => home.set(i.id, rest));
    }
  }

  private roads(home: Map<string, string>, drawn: Set<string>): Road[] {
    const roads = new Map<string, Road>();
    for (const edge of this.data.edges) {
      if (!LINKS.has(edge.kind)) continue;
      const from = home.get(edge.from), to = home.get(edge.to);
      if (!from || !to || from === to || !drawn.has(from) || !drawn.has(to)) continue;
      const id = `${from}>${to}`;
      const known = roads.get(id);
      if (known) known.certain ||= edge.certain;
      else roads.set(id, { id, from, to, certain: edge.certain });
    }
    return [...roads.values()];
  }

  /** The box that stands for a place in the code, even when it is folded away. */
  boxFor(id: string | null, { boxes }: Drawing): string | null {
    if (!id) return null;
    const file = this.byId.get(id)?.file ?? "";
    return [id, file, `folder:${this.folderOf(file)}`].find((x) => boxes.some((b) => b.id === x && (x === id || !b.group))) ?? null;
  }

  search(text: string): MapNode[] {
    const words = text.toLowerCase().trim();
    if (!words) return [];
    const score = (n: MapNode) => (n.name.toLowerCase() === words ? 0 : n.name.toLowerCase().startsWith(words) ? 1 : 2);
    return this.data.nodes
      .filter((n) => ["file", "function", "class", "endpoint", "graph", "package"].includes(n.kind) && n.name.toLowerCase().includes(words))
      .sort((a, b) => score(a) - score(b) || (b.weight ?? 0) - (a.weight ?? 0) || a.name.localeCompare(b.name))
      .slice(0, 12);
  }
}
