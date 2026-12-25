import type { ElkExtendedEdge, ElkNode } from "elkjs/lib/elk-api";
import type { Box, Drawing } from "./mapModel";

export interface Place { x: number; y: number; width: number; height: number }
export interface Layout { places: Map<string, Place>; paths: Map<string, { x: number; y: number }[]> }

const boxWidth = (label: string, note?: string) => Math.min(250, Math.max(96, 46 + label.length * 7.3 + (note ? note.length * 6.4 + 10 : 0)));
let engine: Promise<InstanceType<typeof import("elkjs/lib/elk.bundled.js").default>> | null = null;

/** ELK computes the drawing. It is loaded only when a map is shown. */
export async function layout(drawing: Drawing, direction: "RIGHT" | "DOWN" = "RIGHT"): Promise<Layout> {
  engine ??= import("elkjs/lib/elk.bundled.js").then(({ default: Elk }) => new Elk());
  const spacing = {
    "elk.spacing.nodeNode": "16", "elk.layered.spacing.nodeNodeBetweenLayers": "46", "elk.spacing.edgeNode": "14",
    "elk.spacing.edgeEdge": "9", "elk.layered.spacing.edgeNodeBetweenLayers": "14",
  };
  const least = (width: number, height: number) => (direction === "DOWN" ? `(${height},${width})` : `(${width},${height})`); // ELK turns this value with the drawing
  const nodes = new Map<string, ElkNode>(drawing.boxes.map((b): [string, ElkNode] => [b.id, b.group
    ? {
      id: b.id, children: [], layoutOptions: {
        ...spacing, "elk.padding": "[top=34,left=12,bottom=12,right=12]",
        "elk.nodeSize.constraints": "MINIMUM_SIZE", "elk.nodeSize.minimum": least(24 + b.label.length * 7, 60),
      },
    }
    : {
      id: b.id, width: boxWidth(b.label, b.note), height: 36,
      layoutOptions: b.last ? { "elk.layered.layering.layerConstraint": "LAST" } : undefined,
    }]));
  const top: ElkNode[] = [];
  for (const box of drawing.boxes) {
    const node = nodes.get(box.id)!;
    const parent = box.parent ? nodes.get(box.parent) : undefined;
    if (parent) parent.children!.push(node);
    else top.push(node);
  }
  const edges: ElkExtendedEdge[] = drawing.roads.map((r) => ({ id: r.id, sources: [r.from], targets: [r.to] }));
  const result = await (await engine).layout({
    id: "root", children: top, edges,
    layoutOptions: {
      ...spacing, "elk.algorithm": "layered", "elk.direction": direction, "elk.hierarchyHandling": "INCLUDE_CHILDREN",
      "elk.edgeRouting": "ORTHOGONAL", "elk.json.edgeCoords": "ROOT",
      "elk.layered.considerModelOrder.strategy": "NODES_AND_EDGES", "elk.separateConnectedComponents": "false",
    },
  });
  const places = new Map<string, Place>();
  const read = (node: ElkNode) => {
    for (const child of node.children ?? []) {
      places.set(child.id, { x: child.x ?? 0, y: child.y ?? 0, width: child.width ?? 100, height: child.height ?? 36 });
      read(child);
    }
  };
  read(result);
  const paths = new Map<string, { x: number; y: number }[]>();
  for (const edge of result.edges ?? []) {
    const section = edge.sections?.[0];
    if (section) paths.set(edge.id, [section.startPoint, ...(section.bendPoints ?? []), section.endPoint]);
  }
  return { places, paths };
}

/** Orthogonal line with slightly cut corners, like a road on a survey sheet. */
export function pathOf(points: { x: number; y: number }[], cut = 5): string {
  if (points.length < 2) return "";
  let path = `M${points[0]!.x},${points[0]!.y}`;
  for (let i = 1; i < points.length - 1; i++) {
    const [a, b, c] = [points[i - 1]!, points[i]!, points[i + 1]!];
    const toward = (p: typeof a) => {
      const length = Math.hypot(p.x - b.x, p.y - b.y) || 1;
      const part = Math.min(cut, length / 2) / length;
      return `${b.x + (p.x - b.x) * part},${b.y + (p.y - b.y) * part}`;
    };
    path += `L${toward(a)}L${toward(c)}`;
  }
  return `${path}L${points.at(-1)!.x},${points.at(-1)!.y}`;
}

const GAP = 10;
const HEAD = 28;
const PAD = 10;

/** Put boxes in rows, then stretch every row so the land is fully covered. */
function rows(sizes: { width: number; height: number }[], width: number): Place[] {
  const lines: number[][] = [[]];
  let used = 0;
  sizes.forEach((size, i) => {
    if (used > 0 && used + size.width > width) { lines.push([]); used = 0; }
    lines.at(-1)!.push(i);
    used += size.width + GAP;
  });
  const places: Place[] = [];
  let y = 0;
  for (const line of lines) {
    if (line.length === 0) continue;
    const natural = line.reduce((sum, i) => sum + sizes[i]!.width, 0);
    const room = width - GAP * (line.length - 1);
    const height = Math.max(...line.map((i) => sizes[i]!.height));
    let x = 0;
    for (const i of line) {
      const share = (sizes[i]!.width / natural) * room;
      places[i] = { x, y, width: share, height };
      x += share + GAP;
    }
    y += height + GAP;
  }
  return places;
}

const bottom = (places: Place[]) => Math.max(0, ...places.map((p) => p.y + p.height));

/** The project as one sheet of land: folders are districts, files are plots. Picks the width that fits the screen best. */
export function sheet(drawing: Drawing, screen: { width: number; height: number }): Layout {
  const inside = new Map<string | undefined, Box[]>();
  for (const box of drawing.boxes) inside.set(box.parent, [...(inside.get(box.parent) ?? []), box]);
  const memo = new Map<string, { width: number; height: number }>();
  const size = (box: Box): { width: number; height: number } => {
    const known = memo.get(box.id);
    if (known) return known;
    let found = { width: boxWidth(box.label, box.note), height: 42 + Math.min(3, Math.floor((box.weight ?? 0) / 12)) * 10 };
    if (box.group) {
      const parts = (inside.get(box.id) ?? []).map(size);
      const area = parts.reduce((sum, p) => sum + (p.width + GAP) * (p.height + GAP), 0);
      const width = Math.max(40 + box.label.length * 7.2, ...parts.map((p) => p.width), Math.sqrt(area * 2.1));
      found = { width: width + 2 * PAD, height: bottom(rows(parts, width)) + HEAD + PAD };
    }
    memo.set(box.id, found);
    return found;
  };
  const build = (width: number) => {
    const places = new Map<string, Place>();
    const fill = (parent: string | undefined, room: number): number => {
      const boxes = inside.get(parent) ?? [];
      const found = rows(boxes.map(size), room);
      // Groups may need less or more height now that their width changed, so settle the rows again.
      const settled = boxes.map((box, i) => {
        const natural = size(box).width;
        return { width: natural, height: box.group ? HEAD + PAD + fill(box.id, found[i]!.width - 2 * PAD) : size(box).height };
      });
      const final = rows(settled, room);
      boxes.forEach((box, i) => {
        const p = final[i]!;
        places.set(box.id, parent === undefined ? p : { ...p, x: p.x + PAD, y: p.y + HEAD });
      });
      return bottom(final);
    };
    const height = fill(undefined, width);
    // Let plots in a tall row use the free height of their district.
    for (const box of drawing.boxes) {
      const parts = box.group ? inside.get(box.id) ?? [] : [];
      if (parts.length === 0) continue;
      const free = places.get(box.id)!.height - HEAD - PAD - bottom(parts.map((p) => ({ ...places.get(p.id)!, y: places.get(p.id)!.y - HEAD })));
      if (free <= 1) continue;
      const tops = [...new Set(parts.map((p) => places.get(p.id)!.y))].sort((a, b) => a - b);
      const extra = Math.min(free / tops.length, 34);
      for (const p of parts) {
        const at = places.get(p.id)!;
        places.set(p.id, { ...at, y: at.y + extra * tops.indexOf(at.y), height: at.height + extra });
      }
    }
    return { places, width, height };
  };
  const widest = Math.max(360, ...(inside.get(undefined) ?? []).map((b) => size(b).width));
  let best = build(widest);
  let zoom = 0;
  for (let width = widest; width <= 2600; width += 80) {
    const next = build(width);
    const fits = Math.min(screen.width / next.width, screen.height / next.height, 1.3);
    if (fits > zoom + 0.005) { best = next; zoom = fits; }
  }
  const places = best.places;
  const parents = new Map(drawing.boxes.map((b) => [b.id, b.parent]));
  const middle = (id: string) => {
    const at = places.get(id)!;
    let x = at.x + at.width / 2, y = at.y + at.height / 2;
    for (let up = parents.get(id); up; up = parents.get(up)) { x += places.get(up)!.x; y += places.get(up)!.y; }
    return { x, y, width: at.width, height: at.height };
  };
  const paths: Layout["paths"] = new Map();
  for (const road of drawing.roads) {
    const [a, b] = [middle(road.from), middle(road.to)];
    paths.set(road.id, [edgeOf(a, b), edgeOf(b, a)]);
  }
  return { places, paths };
}

/** Where a straight line from the middle of `a` to the middle of `b` leaves the box `a`. */
function edgeOf(a: Place, b: Place): { x: number; y: number } {
  const [dx, dy] = [b.x - a.x, b.y - a.y];
  const reach = Math.min(dx ? a.width / 2 / Math.abs(dx) : Infinity, dy ? a.height / 2 / Math.abs(dy) : Infinity, 1);
  return { x: a.x + dx * reach, y: a.y + dy * reach };
}
