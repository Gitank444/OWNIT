import type { MapData, MapNode, State } from "./api";
import { HUES, type Hue } from "./palette";

/** One thing on an island: a file, "more files", a folded folder, or an outside service. */
export interface Province {
  id: string; label: string; kind: "file" | "folder" | "rest" | "service" | "function"; state: State; counted: boolean;
  sub?: string; title: string; hue: Hue; owned: number; core: number;
}
export interface Island { id: string; name: string; hue: Hue; provinces: Province[]; folded: boolean; owned: number; core: number }
export interface Link { from: string; to: string; certain: boolean; count: number }
/** What is drawn. `home` says which province stands for a place in the code. */
export interface Drawing { islands: Island[]; services: Province[]; home: Map<string, string>; links: Link[] }

/** `need`: files that must be drawn. `keep`: folders that must at least be an island of their own. */
export interface MapView { opened: string[]; tests: boolean; services: boolean; list?: boolean; need?: string[]; keep?: string[] }
/** How much may be shown before text gets too small. The layout tries richer detail first. */
export interface Detail { files: number; folders: number }

const LINKS = new Set(["calls", "imports", "handles", "depends", "references"]);
const many = (n: number, one: string, more = `${one}s`) => `${n} ${n === 1 ? one : more}`;

/** A file or folder is as far along as its core functions together. */
export function combine(states: State[]): State {
  if (states.length === 0) return "unknown";
  if (states.every((s) => s === "owned")) return "owned";
  if (states.some((s) => s === "owned" || s === "practised")) return "practised";
  return states.some((s) => s === "seen") ? "seen" : "unknown";
}

export interface Land { folder: string; name: string; hue: Hue; files: MapNode[]; core: number; owned: number; weight: number; ownedWeight: number }

export class ProjectMap {
  readonly byId: Map<string, MapNode>;
  readonly files: MapNode[];
  /** All folders with files, most important first. The order, and so the colour, does not depend on progress or screen. */
  readonly lands: Land[];
  private readonly landOf = new Map<string, Land>();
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
    const folders = new Map<string, MapNode[]>();
    for (const file of this.files) {
      const folder = this.folderOf(file.id);
      folders.set(folder, [...(folders.get(folder) ?? []), file]);
    }
    const heavy = (list: MapNode[]) => list.reduce((sum, f) => sum + this.weight(f.id), 0);
    this.lands = [...folders].map(([folder, files]) => ({ folder, files, heavy: heavy(files), test: files.every((f) => f.test), hollow: files.every((f) => this.hollow(f)) }))
      .sort((a, b) => Number(a.test) - Number(b.test) || Number(a.hollow) - Number(b.hollow) || b.heavy - a.heavy || a.folder.localeCompare(b.folder))
      .map(({ folder, files }, i) => {
        const core = files.flatMap((f) => this.items(f.id)).filter((n) => n.core);
        const sum = (list: MapNode[]) => list.reduce((s, n) => s + (n.weight ?? 0), 0);
        const owned = core.filter((n) => n.state === "owned");
        return { folder, name: folder.replace(/\/$/, "") || "Top folder", hue: HUES[i % HUES.length]!, files, core: core.length, owned: owned.length, weight: sum(core), ownedWeight: sum(owned) };
      });
    for (const land of this.lands) this.landOf.set(land.folder, land);
  }

  folderOf(file: string): string {
    const cut = file.lastIndexOf("/");
    return cut < 0 ? "" : file.slice(0, cut + 1);
  }

  /** The island of a file or function. */
  land(id: string): Land | undefined {
    const file = this.byId.get(id)?.file || id.split("::")[0]!;
    return this.landOf.get(this.folderOf(file));
  }

  hueOf(id: string): Hue {
    return this.land(id)?.hue ?? "none";
  }

  /** Functions of a file: those that count first, then the most important ones. */
  items(file: string): MapNode[] {
    return (this.inFile.get(file) ?? [])
      .filter((n) => n.kind === "function" || n.kind === "graph")
      .sort((a, b) => Number(b.core ?? false) - Number(a.core ?? false) || (b.weight ?? 0) - (a.weight ?? 0) || a.line - b.line);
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

  draw(view: MapView, detail: Detail): Drawing {
    const need = new Set((view.need ?? []).map((id) => this.byId.get(id)?.file || id));
    const lands = this.lands
      .map((land) => ({ land, files: land.files.filter((f) => need.has(f.id) || ((view.tests || !f.test) && !this.hollow(f))) }))
      .filter((l) => l.files.length > 0);
    const home = new Map<string, string>();
    const own = (file: string, province: string) => {
      home.set(file, province);
      for (const node of this.inFile.get(file) ?? []) home.set(node.id, province);
    };
    const wanted = ({ land, files }: (typeof lands)[number]) => view.opened.includes(land.folder) || files.some((f) => need.has(f.id));
    // Every folder is at least a small island. Only when there are very many, the last ones share one.
    const shown = lands.length <= detail.folders ? lands : lands.filter((l, i) => i < detail.folders - 1 || wanted(l) || view.keep?.includes(l.land.folder));
    let left = detail.files;
    const islands: Island[] = [];
    for (const [i, { land, files }] of shown.entries()) {
      const later = shown.length - i - 1;
      const must = wanted({ land, files });
      // Needed files are chosen first, but every file keeps its usual place: a click must not move the map.
      const usual = [...files].sort((a, b) => this.weight(b.id) - this.weight(a.id) || a.id.localeCompare(b.id));
      const sorted = [...usual].sort((a, b) => Number(need.has(b.id)) - Number(need.has(a.id)));
      const forced = view.opened.includes(land.folder) ? sorted.length : sorted.filter((f) => need.has(f.id)).length;
      const room = Math.floor(left - later * 0.5);
      const count = Math.min(sorted.length, Math.max(forced, Math.min(room, 9)));
      const base = { id: `folder:${land.folder}`, name: land.name, hue: land.hue, owned: land.owned, core: land.core };
      if (!must && count < Math.min(2, sorted.length)) {
        left -= 0.5;
        files.forEach((f) => own(f.id, base.id));
        islands.push({ ...base, folded: true, provinces: [{
          id: base.id, label: land.name, kind: "folder", state: combine(files.flatMap((f) => this.states(f.id))), counted: land.core > 0,
          sub: many(files.length, "file"), title: `folder ${land.name}`, hue: land.hue, owned: land.owned, core: land.core,
        }] });
        continue;
      }
      const all = count >= sorted.length - 1 ? sorted.length : count;
      const chosen = new Set(sorted.slice(0, all));
      const provinces = usual.filter((f) => chosen.has(f)).map((f) => { own(f.id, f.id); return this.province(f, land.hue); });
      if (all < sorted.length) {
        const id = `rest:${land.folder}`;
        sorted.slice(all).forEach((f) => own(f.id, id));
        provinces.push({ id, label: `${sorted.length - all} more files`, kind: "rest", state: "unknown", counted: false, title: `Show all files of ${land.name}`, hue: land.hue, owned: 0, core: 0 });
      }
      left -= provinces.length;
      islands.push({ ...base, folded: false, provinces });
    }
    const hidden = lands.filter((l) => !shown.includes(l));
    if (hidden.length > 0) {
      hidden.forEach((l) => l.files.forEach((f) => own(f.id, "rest:folders")));
      islands.push({ id: "rest:folders", name: many(hidden.length, "more folder"), hue: "none", folded: true, owned: 0, core: 0, provinces: [{
        id: "rest:folders", label: many(hidden.length, "more folder"), kind: "rest", state: "unknown", counted: false, sub: view.list ? "Show them in the list" : "Not drawn here", title: view.list ? "Show all folders in the list" : "Folders that are not drawn here", hue: "none", owned: 0, core: 0,
      }] });
    }
    const services = (view.services ? this.data.nodes.filter((n) => n.kind === "package" && n.service).slice(0, 5) : []).map((s): Province => {
      home.set(s.id, s.id);
      return { id: s.id, label: s.name, kind: "service", state: "unknown", counted: false, sub: s.service, title: `${s.name}, outside service`, hue: "none", owned: 0, core: 0 };
    });
    return { islands, services, home, links: this.links(home) };
  }

  private province(file: MapNode, hue: Hue): Province {
    const states = this.states(file.id);
    const routes = (this.inFile.get(file.id) ?? []).filter((n) => n.kind === "endpoint").length;
    const owned = states.filter((s) => s === "owned").length;
    return {
      id: file.id, label: file.id.slice(this.folderOf(file.id).length), kind: "file", state: combine(states), counted: states.length > 0, title: file.id, hue,
      sub: owned > 0 && owned < states.length ? `${owned} of ${states.length} owned` : routes ? many(routes, "request") : states.length > 0 ? `${states.length} core` : undefined,
      owned, core: states.length,
    };
  }

  /** One file as an island of its own: its functions are the provinces. */
  closeUp(file: string, most = 12, first?: string): Island {
    const land = this.land(file);
    const items = this.items(file).sort((a, b) => Number(b.id === first) - Number(a.id === first)).slice(0, most);
    const states = this.states(file);
    return {
      id: `file:${file}`, name: file.slice(this.folderOf(file).length), hue: land?.hue ?? "none", folded: false, owned: states.filter((s) => s === "owned").length, core: states.length,
      provinces: items.map((n) => ({ id: n.id, label: n.name, kind: "function", state: n.state, counted: Boolean(n.core), title: n.name, hue: land?.hue ?? "none", owned: Number(n.state === "owned"), core: Number(Boolean(n.core)) })),
    };
  }

  private links(home: Map<string, string>): Link[] {
    const links = new Map<string, Link>();
    for (const edge of this.data.edges) {
      if (!LINKS.has(edge.kind)) continue;
      const from = home.get(edge.from), to = home.get(edge.to);
      if (!from || !to || from === to) continue;
      const known = links.get(`${from}>${to}`);
      if (known) { known.certain ||= edge.certain; known.count += 1; }
      else links.set(`${from}>${to}`, { from, to, certain: edge.certain, count: 1 });
    }
    return [...links.values()];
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
