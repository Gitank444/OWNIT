import { ReactFlow, ViewportPortal, type Edge, type Node, type ReactFlowInstance } from "@xyflow/react";
import { Fragment, memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { MapNode } from "../lib/api";
import { chart, column, FONT, READABLE, place, seeded, startZoom, type Atlas as Sheet, type Rect } from "../lib/atlas";
import type { Drawing, Island, Link, MapView, ProjectMap, Province } from "../lib/mapModel";
import { firstWays, summarise } from "../lib/marks";
import { curve, routers } from "../lib/routes";
import { Icon, serviceIcon, type IconName } from "./Icon";
import { STATE_NAMES, StateMark } from "./ui";

/** What a province shows instead of its state, in "Break it" and "Watch a request". */
export interface Mark { tone: "fail" | "may" | "said" | "now" | "trail" | "target"; text: string; words: string; step?: string; names?: string[]; delay?: number; door?: boolean }
/** Marks and ways use ids from the code. The map puts them on the file (or folder) that is drawn. */
export interface Way { from: string; to: string; look: "fail" | "may" | "trail" | "walk"; delay?: number; turn?: number; dim?: boolean }
export interface Paint { marks: Map<string, Mark>; ways: Way[]; quiet: "grey" | "pale" }

const MARK_ICON: Record<Mark["tone"], IconName> = { fail: "cross", target: "break", may: "maybe", said: "flag", now: "play", trail: "next" };
const calm = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

/** Water, coasts, islands and the calm lines between them. Pure decoration for a screen reader: the provinces carry the names. */
const LandLayer = memo(function LandLayer({ drawing, sheet, grey, pale = false, lines = true, names = true }: { drawing: Drawing; sheet: Sheet; grey: boolean; pale?: boolean; lines?: boolean; names?: boolean }) {
  const waves = useMemo(() => {
    let path = "";
    for (let i = 0; i < 46; i++) {
      const x = seeded("wave", i * 2) * (sheet.width + 500) - 250, y = seeded("wave", i * 2 + 1) * (sheet.height + 300) - 150;
      const near = [...sheet.islands.map((l) => l.rect), ...sheet.provinces.values()].some((r) => x + 30 > r.x - 40 && x < r.x + r.width + 40 && y + 9 > r.y - 40 && y - 9 < r.y + r.height + 40);
      if (!near) path += `M${x.toFixed(0)},${y.toFixed(0)}q7,-7 14,0t14,0`;
    }
    return path;
  }, [sheet]);
  const seaways = useMemo(() => (lines ? bundles(drawing, sheet) : []), [lines, drawing, sheet]);
  return (
    <svg className="pointer-events-none absolute top-0 left-0 overflow-visible" width={sheet.width} height={sheet.height} aria-hidden>
      <path d={waves} fill="none" stroke="var(--wave)" strokeWidth="2" strokeLinecap="round" />
      {([[60, "--shallow"], [26, "--shore"]] as const).map(([width, colour]) => (
        <path key={colour} d={sheet.islands.map((l) => l.coast).join("")} fill="none" stroke={`var(${colour})`} strokeWidth={width} strokeLinejoin="round" />
      ))}
      {seaways.map((way) => <path key={way.id} d={way.path} fill="none" stroke="var(--ink)" strokeWidth={way.width} strokeDasharray="0.1 8" strokeLinecap="round" opacity={grey ? 0.18 : 0.42} />)}
      {sheet.islands.map(({ island, coast, title, note }) => (
        <g key={island.id} data-hue={grey ? "none" : island.hue}>
          <path d={coast} fill="var(--t)" stroke="var(--c)" strokeWidth={pale ? 1.4 : 2.5} />
          {names && !island.folded && <text x={title.x} y={title.y + 21} fill={grey ? "var(--muted)" : "var(--ink)"} className="font-head" fontSize="21" fontWeight="800">{fit(island.name, title.width, 21)}</text>}
          {names && note && !grey && !pale && <text x={note.x + note.width} y={note.y + 20} textAnchor="end" fill="var(--ink)" fontSize="14" fontWeight="650">{island.owned} of {island.core} owned</text>}
        </g>
      ))}
    </svg>
  );
});

/** Keep the end of a long path: the last folder says most. */
function fit(name: string, width: number, size: number): string {
  const most = Math.floor(width / (size * 0.545));
  return name.length <= most + 1 ? name : `…${name.slice(-(most - 1))}`;
}

/** One dotted line for all links between two islands, the busiest pairs first. */
function bundles(drawing: Drawing, sheet: Sheet) {
  const homes = new Map(drawing.islands.flatMap((i) => i.provinces.map((p) => [p.id, i.id] as const)));
  const pairs = new Map<string, { a: string; b: string; count: number }>();
  for (const link of drawing.links) {
    const [a, b] = [homes.get(link.from), homes.get(link.to)].sort();
    if (!a || !b || a === b || a === "rest:folders" || b === "rest:folders") continue;
    const pair = pairs.get(`${a}|${b}`) ?? { a, b, count: 0 };
    pair.count += link.count;
    pairs.set(`${a}|${b}`, pair);
  }
  const { sea } = routers(sheet);
  return [...pairs].sort(([, x], [, y]) => y.count - x.count).slice(0, 9).flatMap(([id, { a, b, count }]) => {
    const way = sea.route(a, b);
    return way ? [{ id, path: curve(way, 46), width: count > 6 ? 3.6 : 2.6 }] : [];
  });
}

interface BoxProps {
  province: Province; rect: Rect; paint: "map" | "grey" | "pale"; mark?: Mark; chosen: boolean; faded: boolean; tie?: string; fresh: boolean;
  cells?: MapNode[]; cell?: string | null; core?: Set<string>; choose?: (id: string) => void; point?: (id: string | null) => void;
}

const ProvinceBox = memo(function ProvinceBox({ province: p, rect, paint, mark, chosen, faded, tie, fresh, cells, cell, choose, point }: BoxProps) {
  const plain = paint !== "map" || faded;
  const state = p.counted ? p.state : "none";
  // The name for a screen reader starts with what everybody sees.
  const sub = tie ?? p.sub, text = mark && fitted(mark, rect.width);
  const plainName = `${p.title.endsWith(p.label) ? p.title : p.label}${sub ? ` ${sub}` : ""}`;
  const waits = Boolean(mark?.delay); // the file looks normal until the break arrives
  const seen = mark ? `${waits ? `${plainName} ` : ""}${text} ${p.label}${mark.step ? ` ${mark.step}` : ""}, ${p.title}` : plainName;
  const words = [seen, p.counted && paint === "map" ? STATE_NAMES[p.state] : "", mark?.words].filter(Boolean).join(", ");
  const open = cells && cells.length > 0;
  const Tag = choose ? "button" : "div";
  return (
    <div className="absolute" data-hue={paint === "grey" ? "none" : p.hue} style={{ left: rect.x, top: rect.y, width: rect.width, height: rect.height }}>
      <Tag {...(choose ? { type: "button" as const, onClick: () => choose(p.id), onPointerEnter: () => point?.(p.id), onPointerLeave: () => point?.(null), onFocus: () => point?.(p.id), onBlur: () => point?.(null) } : { role: "img" })}
        className="province" data-kind={p.kind} data-state={state} data-plain={plain || undefined} data-chosen={chosen || undefined} data-tie={tie ? true : undefined} data-mark={mark?.tone} data-fresh={fresh || undefined} data-open={open || undefined}
        aria-label={words} title={p.title} aria-pressed={choose && p.kind !== "rest" && p.kind !== "folder" ? chosen : undefined}>
        {state === "owned" && !plain && <span className="flood" aria-hidden />}
        {!open && (!mark || waits) && <span className="province-text">
          {p.kind === "service" && <Icon name={serviceIcon(p.sub ?? "")} size={20} />}
          <span className="min-w-0">
            <span className="province-name">{p.label} </span>
            {sub && <span className="province-sub">{sub}</span>}
          </span>
        </span>}
        {state === "owned" && !plain && !open && <span className="stamp" aria-hidden><Icon name="check" size={16} weight={3.2} /></span>}
        {mark && <span key={`${mark.tone}${mark.text}`} className="mark" data-tone={mark.tone} style={{ animationDelay: `${mark.delay ?? 0}s` }}>
          <Icon name={MARK_ICON[mark.tone]} size={18} weight={2.8} />
          <span className="min-w-0"><span className="province-name"><Soft text={text!} /> </span><span className="province-sub">{p.label} </span></span>{mark.step && <b className="mark-step">{mark.step}</b>}
        </span>}
      </Tag>
      {open && <Streets province={p} rect={rect} cells={cells} cell={cell} choose={choose} />}
    </div>
  );
});

/** What fits on two lines of the box. The side panel lists all names. */
const fitted = (mark: Mark, width: number) => summarise(mark.names ?? [mark.text], Math.floor(((width - (mark.step ? 76 : 48)) / 8.6) * 1.8));

/** Long names break after a dot or underscore, and before a slash. */
const Soft = ({ text }: { text: string }) => <>{text.split(/(?<=[A-Za-z0-9][._])|(?=\/)/).map((part, i) => <Fragment key={i}>{i > 0 && <wbr />}{part}</Fragment>)}</>;

const STREETS = 15;
/** The functions of a file, small enough to fit inside. They can be read after zooming in. */
function streets(count: number, rect: Rect) {
  let best = { scale: 0, columns: 1 };
  for (let columns = 1; columns <= 5; columns++) {
    const lines = Math.ceil(count / columns);
    const scale = Math.min((rect.width - 4) / (columns * 178 + 30), (rect.height - 4) / (lines * 46 + 56), 0.52);
    if (scale > best.scale) best = { scale, columns };
  }
  return best;
}

function Streets({ province, rect, cells, cell, choose }: { province: Province; rect: Rect; cells: MapNode[]; cell?: string | null; choose?: (id: string) => void }) {
  const shown = cells.length > STREETS ? cells.slice(0, STREETS - 1) : cells;
  const { scale, columns } = streets(Math.min(cells.length, STREETS), rect);
  return (
    <div className="streets" style={{ width: rect.width / scale, height: rect.height / scale, transform: `scale(${scale})` }}>
      <p aria-hidden className="font-head text-[17px] font-extrabold">{province.label}</p>
      <div className="grid gap-1.5" style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}>
        {shown.map((n) => (
          <button key={n.id} type="button" className="street" data-state={n.core ? n.state : "none"} aria-pressed={cell === n.id} onClick={() => choose?.(n.id)}
            aria-label={`${n.name}, ${n.core ? STATE_NAMES[n.state] : "not part of your score"}`} title={n.name}>
            {n.core && <StateMark state={n.state} size={15} />}<span className="truncate">{n.name.split(".").at(-1)}</span>
          </button>
        ))}
        {shown.length < cells.length && <button type="button" className="street" data-state="none" onClick={() => choose?.(province.id)}>{cells.length - shown.length} more in the panel</button>}
      </div>
    </div>
  );
}

/** Lines of one file, or the way of a break or a request. They run in the gaps and never cross a box. */
function Ways({ sheet, ways }: { sheet: Sheet; ways: { id: string; from: string; to: string; look: Way["look"] | "link" | "unsure"; delay?: number; dim?: boolean }[] }) {
  const router = useMemo(() => routers(sheet).land, [sheet]);
  const drawn = useMemo(() => ways.flatMap((w) => { const points = router.route(w.from, w.to); return points ? [{ ...w, start: points[0]!, path: curve(points, 12) }] : []; }).sort((a, b) => Number(b.dim ?? false) - Number(a.dim ?? false)), [router, ways]);
  return (
    <svg className="pointer-events-none absolute top-0 left-0 overflow-visible" width={sheet.width} height={sheet.height} aria-hidden>
      <defs>
        {(["ink", "fail"] as const).map((c) => <marker key={c} id={`tip-${c}`} viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="15" markerHeight="15" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0.5 L9.5 5 L0 9.5z" fill={`var(--${c})`} /></marker>)}
      </defs>
      {drawn.map((w) => <path key={`${w.id}-edge`} d={w.path} className="way-edge" data-look={w.look} data-dim={w.dim || undefined} style={{ animationDelay: `${(w.delay ?? 0) + 0.25}s` }} />)}
      {drawn.map((w) => <path key={w.id} d={w.path} pathLength={w.look === "fail" || w.look === "walk" ? 1 : undefined} className="way" data-look={w.look} data-dim={w.dim || undefined} style={{ animationDelay: `${w.delay ?? 0}s` }}
        markerEnd={w.look === "fail" || w.look === "may" ? undefined : "url(#tip-ink)"} />)}
      {drawn.filter((w) => !w.dim).map((w) => <circle key={`${w.id}-start`} cx={w.start.x} cy={w.start.y} r="6" className="way-start" data-look={w.look} style={{ animationDelay: `${w.delay ?? 0}s` }} />)}
      {drawn.filter((w) => w.look === "walk").map((w) => <circle key={`${w.id}-dot`} r="8" className="traveller" style={{ offsetPath: `path("${w.path}")` }} />)}
    </svg>
  );
}

export interface AtlasProps {
  map: ProjectMap; view: MapView; label: string; className?: string;
  /** "sail": drag and zoom. "still": fits the width, no zoom, for reports and small views. */
  mode?: "sail" | "still";
  paint?: Paint; chosen?: string | null; choose?: (id: string) => void; follow?: string | null;
  fits?: (province: Province) => boolean; // others are faded
  fresh?: Set<string>; tools?: ReactNode; legend?: ReactNode;
}

/** The project as islands in the sea. Phones get one long column instead of a tiny map. */
export function Atlas({ map, view, label, className = "", mode = "sail", paint, chosen = null, choose, follow, fits, fresh, tools, legend }: AtlasProps) {
  const frame = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState<{ width: number; height: number } | null>(null);
  useLayoutEffect(() => {
    const node = frame.current!;
    const read = () => { const r = node.getBoundingClientRect(); if (r.width > 0) setSize((s) => (s && Math.abs(s.width - r.width) < 2 && Math.abs(s.height - r.height) < 2 ? s : { width: r.width, height: r.height })); };
    const watch = new ResizeObserver(read);
    watch.observe(node);
    read();
    return () => watch.disconnect();
  }, []);
  const phone = size !== null && size.width < (mode === "still" ? 400 : 560);
  const sail = mode === "sail" && !phone;
  // Small changes of the window move the map but do not draw a new one.
  const wide = size ? Math.round(size.width / 60) * 60 : 0, tall = size ? (sail ? Math.round(size.height / 60) * 60 : Math.round(wide * (wide < 700 ? 0.95 : 0.62))) : 0;
  const narrow = phone && size ? size.width : 0;
  const drawn = useMemo(() => (!wide ? null : narrow ? column(map, view, narrow) : chart(map, view, { width: wide, height: Math.max(300, tall) })), [map, view, wide, tall, narrow]);
  const [hovered, setHovered] = useState<string | null>(null);
  const [deep, setDeep] = useState<Set<string> | null>(null);
  const canvas = useRef<Canvas>(null);

  const box = drawn && chosen ? drawn.drawing.home.get(chosen) ?? null : null;
  const active = paint ? null : box ?? (hovered && drawn?.atlas.provinces.has(hovered) ? hovered : null);
  const ties = useMemo(() => tiesOf(map, drawn?.drawing, active, active === box ? chosen : null), [map, drawn, active, box, chosen]);
  const ways = useMemo(() => paint ? tidy(paint.ways.flatMap((w) => {
    const from = drawn?.drawing.home.get(w.from), to = drawn?.drawing.home.get(w.to);
    return from && to && from !== to ? [{ ...w, id: `${from}>${to}>${w.look}`, from, to }] : [];
  }), drawn?.drawing.home.get(paint.ways[0]?.from ?? ""))
    : ties.links.map((l) => ({ id: `${l.from}>${l.to}`, from: l.from, to: l.to, look: l.certain ? "link" as const : "unsure" as const })), [paint, drawn, ties]);
  const marks = useMemo(() => gather(paint, drawn?.drawing), [paint, drawn]);
  const pick = useCallback((id: string) => {
    // Choosing a chosen file goes into it.
    if (sail && id === box && !id.startsWith("rest:") && !id.startsWith("folder:") && map.items(id).length > 0 && !deep?.has(id)) canvas.current?.enter(id);
    choose?.(id);
  }, [sail, box, map, deep, choose]);

  const world = drawn && (
    <>
      <LandLayer drawing={drawn.drawing} sheet={drawn.atlas} grey={paint?.quiet === "grey"} pale={paint?.quiet === "pale"} lines={!active && !paint} />
      {ways.length > 0 && !deep && <Ways sheet={drawn.atlas} ways={ways} />}
      {[...drawn.drawing.islands.flatMap((i) => i.provinces), ...drawn.drawing.services].map((p) => (
        <ProvinceBox key={p.id} province={p} rect={drawn.atlas.provinces.get(p.id)!} paint={paint?.quiet ?? "map"} mark={marks.get(p.id)} chosen={p.id === box} tie={ties.words.get(p.id)}
          faded={Boolean((active && p.id !== active && !ties.words.has(p.id)) || (fits && !fits(p)))} fresh={fresh?.has(p.id) ?? false}
          cells={deep?.has(p.id) ? map.items(p.id) : undefined} cell={chosen} choose={choose ? pick : undefined} point={paint ? undefined : setHovered} />
      ))}
    </>
  );
  const scale = drawn && size && !sail ? (phone ? 1 : Math.min(size.width / drawn.atlas.width, 1.35)) : 1;
  return (
    <div className={`flex min-h-0 min-w-0 flex-col bg-sea ${className}`}>
      {(tools || sail) && <div className="flex flex-wrap items-center gap-2 px-4 pt-3 pb-1">
        {tools}
        {sail && <div role="group" aria-label="Zoom" className="ml-auto flex gap-1.5">
          <button className="btn btn-small px-2!" aria-label="Zoom out" onClick={() => canvas.current?.zoom(1 / 1.35)}><Icon name="minus" /></button>
          <button className="btn btn-small px-2!" aria-label="Zoom in" onClick={() => canvas.current?.zoom(1.35)}><Icon name="plus" /></button>
          <button className="btn btn-small" onClick={() => canvas.current?.whole()}><Icon name="whole" size={16} />Whole map</button>
        </div>}
      </div>}
      <div ref={frame} role="region" aria-label={label} data-ready={Boolean(drawn)} className={`relative min-w-0 ${sail ? "min-h-72 flex-1" : "still overflow-hidden"}`}
        style={sail || !drawn ? undefined : { height: drawn.atlas.height * scale, ...onPaper(drawn.atlas) }}>
        {drawn && (sail
          ? <Sail ref={canvas} sheet={drawn.atlas} home={drawn.drawing.home} size={size!} follow={follow} deepen={paint ? undefined : setDeep}>{world}</Sail>
          : <div className="absolute top-0 origin-top-left" style={{ width: drawn.atlas.width, height: drawn.atlas.height, transform: `scale(${scale})`, left: Math.max(0, (size!.width - drawn.atlas.width * scale) / 2) }}>{world}</div>)}
      </div>
      {legend}
    </div>
  );
}

/** Every line once. A break shows one line to each place, and all of the way that the reader has chosen (the lines that are not dim). */
function tidy<T extends Way & { id: string }>(ways: T[], root: string | undefined): T[] {
  const chosen = ways.some((w) => w.dim) ? ways.filter((w) => !w.dim) : [];
  const kept = new Set([...chosen, ...firstWays(ways.filter((w) => w.look === "fail" || w.look === "may"), root), ...ways.filter((w) => w.look === "trail" || w.look === "walk")]);
  return ways.filter((w) => kept.has(w)).sort((a, b) => Number(a.dim ?? false) - Number(b.dim ?? false)).filter((w, i, all) => all.findIndex((o) => o.from === w.from && o.to === w.to) === i);
}

const FIRST: Mark["tone"][] = ["now", "target", "fail", "may", "said", "trail"];
/** One mark per file: the most important one, with the names of all of them. */
function gather(paint: Paint | undefined, drawing: Drawing | undefined): Map<string, Mark> {
  const groups = new Map<string, Mark[]>();
  for (const [id, mark] of paint?.marks ?? []) {
    const home = drawing?.home.get(id);
    if (home) groups.set(home, [...(groups.get(home) ?? []), mark]);
  }
  const merged = [...groups].map(([id, list]): [string, Mark] => {
    const lead = FIRST.map((t) => list.find((m) => m.tone === t)).find(Boolean)!;
    // Start points say more than the functions between them.
    const same = list.filter((m) => m.tone === lead.tone), doors = same.filter((m) => m.door);
    const all = [...new Set((lead.tone === "now" || lead.tone === "target" ? [lead] : doors.length > 0 ? doors : same).map((m) => m.text))];
    return [id, { ...lead, text: all.join(", "), names: all, door: doors.length > 0, words: list.map((m) => m.words).join(", "), delay: Math.min(...list.map((m) => m.delay ?? 0)) }];
  });
  if (merged.some(([, m]) => m.tone === "fail" || m.tone === "may")) {
    merged.sort(([, a], [, b]) => (a.delay ?? 0) - (b.delay ?? 0)).forEach(([, m], i) => { m.step = String(i + 1); });
  }
  return new Map(merged);
}

/** A printed page is narrower than the window: the same map, scaled to the paper. */
function onPaper({ width, height }: Sheet): React.CSSProperties {
  const fit = Math.min(1, PAPER / width);
  return { "--paper": fit, "--paper-width": `${width * fit}px`, "--paper-height": `${height * fit}px` } as React.CSSProperties;
}
const PAPER = 660; // px, an A4 or Letter page with normal margins

/** What the active file (or one function in it) uses, and what uses it. */
function tiesOf(map: ProjectMap, drawing: Drawing | undefined, active: string | null, chosen: string | null): { links: Link[]; words: Map<string, string> } {
  const words = new Map<string, string>();
  if (!drawing || !active) return { links: [], words };
  const one = chosen && chosen.includes("::") ? new Set([chosen]) : null;
  const links = one
    ? map.data.edges.flatMap((e): Link[] => {
      if (!one.has(e.from) && !one.has(e.to)) return [];
      const from = drawing.home.get(e.from), to = drawing.home.get(e.to);
      return from && to && from !== to ? [{ from, to, certain: e.certain, count: 1 }] : [];
    }).filter((l, i, all) => all.findIndex((o) => o.from === l.from && o.to === l.to) === i)
    : drawing.links.filter((l) => l.from === active || l.to === active);
  for (const l of links) {
    const other = l.from === active ? l.to : l.from;
    const word = l.from === active ? "used by it" : "uses it";
    words.set(other, words.has(other) && words.get(other) !== word ? "both ways" : word);
  }
  return { links, words };
}

interface Canvas { zoom: (by: number) => void; whole: () => void; enter: (id: string) => void }

/** Drag, wheel and pinch. React Flow moves the view; everything on it is ours. */
function Sail({ ref, sheet, home, size, follow, deepen, children }: { ref: React.Ref<Canvas>; sheet: Sheet; home: Map<string, string>; size: { width: number; height: number }; follow?: string | null; deepen?: (ids: Set<string> | null) => void; children: ReactNode }) {
  const flow = useRef<ReactFlowInstance | null>(null);
  const [started, setStarted] = useState(false);
  const base = startZoom(sheet, size);
  const look = useCallback(() => {
    const at = flow.current?.getViewport();
    if (!at || !deepen) return;
    if (at.zoom < 1.9) { deepen(null); return; }
    const seen = [...sheet.provinces].filter(([, r]) => (r.x + r.width) * at.zoom + at.x > 0 && r.x * at.zoom + at.x < size.width && (r.y + r.height) * at.zoom + at.y > 0 && r.y * at.zoom + at.y < size.height);
    deepen(new Set(seen.map(([id]) => id)));
  }, [deepen, sheet, size]);
  const center = useCallback((x: number, y: number, zoom: number, duration: number) => {
    void flow.current?.setViewport({ x: size.width / 2 - x * zoom, y: size.height / 2 - y * zoom, zoom }, { duration: calm() ? 0 : duration }).then(look);
  }, [size, look]);
  const whole = useCallback((duration = 450) => {
    // A map that is taller than the window starts at its top.
    center(sheet.width / 2, Math.min(sheet.height / 2, size.height / 2 / base), base, duration);
  }, [center, sheet, base, size]);
  const enter = useCallback((id: string) => {
    const r = sheet.provinces.get(id);
    if (r) center(r.x + r.width / 2, r.y + r.height / 2, Math.min(4.4, Math.max(2, Math.min((size.width * 0.86) / r.width, (size.height * 0.8) / r.height))), 550);
  }, [sheet, size, center]);
  useEffect(() => {
    const canvas: Canvas = { zoom: (by) => void flow.current?.zoomTo(flow.current.getZoom() * by, { duration: calm() ? 0 : 200 }).then(look), whole: () => whole(), enter };
    if (typeof ref === "function") ref(canvas); else if (ref) ref.current = canvas;
  }, [ref, whole, enter, look]);
  useEffect(() => { if (started) whole(0); }, [started, whole]);
  // Follow quietly: the view moves only when the place is not well inside it.
  useEffect(() => {
    const at = flow.current?.getViewport(), r = follow ? sheet.provinces.get(home.get(follow) ?? "") : undefined;
    if (!started || !at || !r) return;
    const left = r.x * at.zoom + at.x, top = r.y * at.zoom + at.y, edge = 24;
    if (left >= edge && top >= edge && left + r.width * at.zoom <= size.width - edge && top + r.height * at.zoom <= size.height - edge) return;
    center(r.x + r.width / 2, r.y + r.height / 2, Math.max(at.zoom, base), 550);
  }, [started, follow, sheet, home, size, base, center]);
  const reach: [[number, number], [number, number]] = useMemo(() => [[-500, -400], [sheet.width + 500, sheet.height + 400]], [sheet]);
  return (
    <ReactFlow nodes={NONE} edges={NO_EDGES} onInit={(instance) => { flow.current = instance; setStarted(true); }} onMoveEnd={look} translateExtent={reach}
      minZoom={0.4} maxZoom={5} nodesDraggable={false} nodesConnectable={false} elementsSelectable={false} disableKeyboardA11y zoomOnDoubleClick={false}>
      <ViewportPortal><div style={{ width: sheet.width, height: sheet.height, visibility: started ? undefined : "hidden" }}>{children}</div></ViewportPortal>
    </ReactFlow>
  );
}
const NONE: Node[] = [];
const NO_EDGES: Edge[] = [];

/** A small picture without buttons, for the start page. `ink` colours the provinces one after the other, once. */
export function AtlasPicture({ sheet, ink = false, labels = false }: { sheet: Sheet; ink?: boolean; labels?: boolean }) {
  let turn = 0;
  return (
    <svg viewBox={`0 0 ${sheet.width} ${sheet.height}`} className="block h-full w-full" aria-hidden preserveAspectRatio="xMidYMid meet" overflow="visible">
      {([[60, "--shallow"], [26, "--shore"]] as const).map(([width, colour]) => <path key={colour} d={sheet.islands.map((l) => l.coast).join("")} fill="none" stroke={`var(${colour})`} strokeWidth={width} strokeLinejoin="round" />)}
      {sheet.islands.map(({ island, coast, title }) => (
        <g key={island.id} data-hue={island.hue}>
          <path d={coast} fill="var(--t)" stroke="var(--c)" strokeWidth={labels ? 2.5 : 6} />
          {labels && !island.folded && <text x={title.x} y={title.y + 21} fill="var(--ink)" className="font-head max-sm:hidden" fontSize="21" fontWeight="800">{fit(island.name, title.width, 21)}</text>}
          {island.folded && labels && <text x={title.x + title.width / 2} y={sheet.provinces.get(island.id)!.y + sheet.provinces.get(island.id)!.height / 2 + 6} textAnchor="middle" fill="var(--ink)" className="font-head max-sm:hidden" fontSize="17" fontWeight="800">{island.name}</text>}
          {island.provinces.filter((p) => p.kind === "file").map((p) => {
            const r = sheet.provinces.get(p.id)!, full = ink ? p.counted : p.state === "owned", half = !ink && p.state === "practised";
            const delay = ink && full ? 0.5 + turn++ * 0.16 : 0;
            return (
              <g key={p.id}>
                <rect {...r} rx="9" fill={p.counted ? "var(--card)" : "var(--t)"} stroke="var(--c)" strokeWidth={labels ? 2 : 4} />
                {half && <path d={`M${r.x + 4},${r.y + r.height / 2}h${r.width - 8}`} stroke="var(--c)" strokeWidth={r.height * 0.45} strokeDasharray="9 9" />}
                {full && <rect {...r} rx="9" fill="var(--c)" className={ink ? "ink" : undefined} style={{ animationDelay: `${delay}s` }} />}
                {labels && <text x={r.x + 16} y={r.y + r.height / 2 + 5} className="max-sm:hidden" fontSize="17.5" fontWeight="650" fill="var(--ink)">{p.label}</text>}
                {labels && full && <g className={ink ? "ink-text" : undefined} style={{ animationDelay: `${delay + 0.25}s` }}><text x={r.x + 16} y={r.y + r.height / 2 + 5} className="max-sm:hidden" fontSize="17.5" fontWeight="650" fill="var(--on)">{p.label}</text>
                  {r.width > 56 + p.label.length * 9.6 && <><circle cx={r.x + r.width - 24} cy={r.y + r.height / 2} r="11" fill="var(--on)" /><path d={`M${r.x + r.width - 29},${r.y + r.height / 2}l3.6,4 6.4-8`} fill="none" stroke="var(--c)" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" /></>}</g>}
              </g>
            );
          })}
        </g>
      ))}
    </svg>
  );
}

/** As many functions as fit with readable text. The first one is the one that matters. */
function closeUp(island: Island, width: number): { drawing: Drawing; sheet: Sheet; shown: Island } {
  const all = island.provinces;
  for (let count = all.length; ; count--) {
    const rest: Province = { ...all[0]!, id: "rest:here", label: `${all.length - count} more`, title: "more functions in this file", kind: "rest", state: "unknown", counted: false };
    const shown = { ...island, provinces: count < all.length ? [...all.slice(0, count), rest] : all };
    const drawing: Drawing = { islands: [shown], services: [], home: new Map(), links: [] };
    const sheet = place(drawing, { width, height: Math.max(230, width * 0.62) });
    if (count <= 1 || (width / sheet.width) * FONT >= READABLE + 1) return { drawing, sheet, shown };
  }
}

/** One island alone, for example a file with its functions beside a question. */
export function IslandView({ island, marks, fresh, label }: { island: Island; marks?: Map<string, Mark>; fresh?: Set<string>; label: string }) {
  const frame = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useLayoutEffect(() => {
    const watch = new ResizeObserver(([e]) => setWidth(Math.round(e?.contentRect.width ?? 0)));
    watch.observe(frame.current!);
    return () => watch.disconnect();
  }, []);
  const drawn = useMemo(() => (width ? closeUp(island, width) : null), [island, width]);
  const sheet = drawn?.sheet;
  const scale = sheet ? Math.min(width / sheet.width, 1.15) : 1;
  return (
    <div ref={frame} role="group" aria-label={label} className="relative overflow-hidden rounded-panel bg-sea" style={{ height: sheet ? sheet.height * scale : 230 }}>
      {drawn && sheet && <div className="absolute top-0 origin-top-left" style={{ width: sheet.width, height: sheet.height, transform: `scale(${scale})`, left: (width - sheet.width * scale) / 2 }}>
        <LandLayer drawing={drawn.drawing} sheet={sheet} grey={false} lines={false} />
        {drawn.shown.provinces.map((p) => <ProvinceBox key={p.id} province={p} rect={sheet.provinces.get(p.id)!} paint="map" mark={marks?.get(p.id)} chosen={false} faded={false} fresh={fresh?.has(p.id) ?? false} />)}
      </div>}
    </div>
  );
}

export function Legend({ children }: { children: ReactNode }) {
  return <div role="group" aria-label="Legend" className="flex flex-wrap justify-end gap-x-4 gap-y-1 px-4 pt-1 pb-3 text-tiny font-semibold"><div className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-box bg-card px-3.5 py-2">{children}</div></div>;
}
