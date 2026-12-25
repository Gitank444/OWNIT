import { Background, BackgroundVariant, Controls, Handle, Position, ReactFlow, type Edge, type EdgeProps, type Node, type NodeProps, type ReactFlowInstance } from "@xyflow/react";
import { motion } from "motion/react";
import { createContext, useContext, useEffect, useMemo, useRef, useState } from "react";
import { layout, pathOf, sheet, type Layout } from "../lib/layout";
import type { Box, Drawing, Road } from "../lib/mapModel";
import { STATE_NAMES, StateMark } from "./ui";

export type Tone = "target" | "will" | "may" | "safe" | "now" | "past";
const TONE_WORDS: Record<Tone, string> = { target: "changed here", will: "fails", may: "can fail", safe: "keeps working", now: "running now", past: "already ran" };

export interface Painted {
  tones?: Map<string, Tone>;
  /** Roads to highlight: "break" draws itself in red, "walk" shows a traveller. */
  roads?: Map<string, { look: "break" | "walk" | "strong"; delay?: number }>;
  dimOthers?: boolean;
  marks?: Map<string, string>; // a short word beside the name
}
interface Shared extends Painted { chosen?: string | null; choose?: (id: string) => void }
const Look = createContext<Shared>({});

type BoxNode = Node<{ box: Box }, "plot" | "parcel">;
type RoadEdge = Edge<{ road: Road; path: string }, "road">;

function Ends() {
  return <><Handle type="target" position={Position.Left} isConnectable={false} /><Handle type="source" position={Position.Right} isConnectable={false} /></>;
}

function Plot({ data: { box } }: NodeProps<BoxNode>) {
  const look = useContext(Look);
  const tone = look.tones?.get(box.id);
  const mark = look.marks?.get(box.id);
  const words = [box.title ?? box.label, box.note, box.counted ? STATE_NAMES[box.state] : "", tone ? TONE_WORDS[tone] : "", mark].filter(Boolean).join(", ");
  return (
    <>
      <Ends />
      <button
        type="button" className="plot nopan" data-state={tone ? undefined : box.state} data-tone={tone} data-chosen={look.chosen === box.id}
        data-dim={Boolean(look.dimOthers && !tone && look.chosen !== box.id)} aria-label={words} title={box.title ?? box.label} onClick={() => look.choose?.(box.id)}
      >
        {box.counted && !tone && <StateMark state={box.state} />}
        {tone && <ToneMark tone={tone} />}
        <span className="plot-name">{box.label}</span>{" "}
        {(mark ?? box.note) && <span className="ml-auto whitespace-nowrap text-[11.5px]">{mark ?? box.note}</span>}
      </button>
    </>
  );
}

export function ToneMark({ tone }: { tone: Tone }) {
  const text = { target: "✕", will: "✕", may: "?", safe: "✓", now: "▶", past: "•" }[tone];
  const colour = { target: "text-flare", will: "text-flare", may: "text-flare", safe: "text-land", now: "text-water", past: "text-water" }[tone];
  return <span aria-hidden className={`font-mono font-semibold ${colour}`}>{text}</span>;
}

function Parcel({ data: { box } }: NodeProps<BoxNode>) {
  const look = useContext(Look);
  return (
    <div className="parcel" data-level={box.level}>
      <Ends />
      <button type="button" className="parcel-name nopan hover:text-water" onClick={() => look.choose?.(box.id)} title={box.title ?? box.label}
        aria-label={`${box.level} ${box.title ?? box.label}${box.counted ? `, ${STATE_NAMES[box.state]}` : ""}`}>
        {box.counted && <StateMark state={box.state} size={11} />}<span className="truncate">{box.label}</span>
      </button>
    </div>
  );
}

function RoadLine({ data }: EdgeProps<RoadEdge>) {
  const look = useContext(Look);
  if (!data) return null;
  const { road, path } = data;
  const mark = look.roads?.get(road.id);
  const linked = look.chosen && (road.from === look.chosen || road.to === look.chosen);
  const colour = mark ? (mark.look === "break" ? "var(--flare)" : "var(--water)") : linked ? "var(--water)" : "var(--pencil)";
  const dash = road.certain ? undefined : "5 5";
  const width = mark ? 3 : linked ? 2.2 : 1.1;
  const faint = mark || linked ? 1 : look.dimOthers || look.chosen ? 0.18 : 0.5;
  return (
    <g>
      <path d={path} fill="none" stroke={mark?.look === "break" ? "var(--line)" : colour} strokeWidth={mark?.look === "break" ? 1.2 : width}
        strokeDasharray={dash} opacity={faint} markerEnd={mark?.look === "break" ? undefined : `url(#tip-${mark || linked ? "strong" : "plain"})`} />
      {mark?.look === "break" && (
        <motion.path d={path} fill="none" stroke={colour} strokeWidth={width} markerEnd="url(#tip-break)"
          initial={{ clipPath: "inset(0 100% 0 0)", opacity: 0 }} animate={{ clipPath: "inset(-20% -20% -20% -20%)", opacity: 1 }}
          strokeDasharray={dash} transition={{ delay: mark.delay ?? 0, duration: 0.45, ease: "easeInOut" }} />
      )}
      {mark?.look === "walk" && (
        <motion.circle key={path} r={6} fill="var(--water)" stroke="var(--sheet)" strokeWidth={2} style={{ offsetPath: `path("${path}")` }}
          initial={{ offsetDistance: "0%" }} animate={{ offsetDistance: "100%" }} transition={{ duration: 0.7, ease: "easeInOut" }} />
      )}
    </g>
  );
}

const nodeTypes = { plot: Plot, parcel: Parcel };
const edgeTypes = { road: RoadLine };

export function Canvas({ drawing, label, painted = {}, chosen, choose, follow, className = "h-full", land = false }: {
  drawing: Drawing; label: string; painted?: Painted; chosen?: string | null; choose?: (id: string) => void;
  follow?: string | null; className?: string;
  /** Draw one sheet of land instead of a path. */
  land?: boolean;
}) {
  const [placed, setPlaced] = useState<{ drawing: Drawing; layout: Layout } | null>(null);
  const [failed, setFailed] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const flow = useRef<ReactFlowInstance<BoxNode, RoadEdge> | null>(null);
  const [visible, setVisible] = useState(false); // on a phone the map is hidden, and a map without size cannot be drawn
  useEffect(() => {
    const watch = new ResizeObserver(([entry]) => setVisible((entry?.contentRect.width ?? 0) > 0));
    if (box.current) watch.observe(box.current);
    return () => watch.disconnect();
  }, []);
  useEffect(() => {
    let current = true;
    const frame = box.current?.getBoundingClientRect();
    const work = land ? Promise.resolve(sheet(drawing, { width: (frame?.width ?? 1000) - 48, height: (frame?.height ?? 600) - 48 })) : layout(drawing, frame && frame.height > frame.width * 1.1 ? "DOWN" : "RIGHT");
    work.then(
      (result) => { if (current) { setPlaced({ drawing, layout: result }); setFailed(false); } },
      () => { if (current) setFailed(true); },
    );
    return () => { current = false; };
  }, [drawing, land]);

  const nodes = useMemo<BoxNode[]>(() => (placed?.drawing.boxes ?? []).flatMap((box) => {
    const place = placed!.layout.places.get(box.id);
    return place ? [{
      id: box.id, type: box.group ? "parcel" as const : "plot" as const, data: { box }, position: { x: place.x, y: place.y },
      parentId: box.parent, width: place.width, height: place.height, style: { width: place.width, height: place.height },
      zIndex: box.level === "folder" ? 0 : box.level === "file" ? 1 : 10,
    }] : [];
  }), [placed]);
  const edges = useMemo<RoadEdge[]>(() => (placed?.drawing.roads ?? []).flatMap((road) => {
    const points = placed!.layout.paths.get(road.id);
    return points ? [{ id: road.id, type: "road" as const, source: road.from, target: road.to, data: { road, path: pathOf(points) }, zIndex: chosen === road.from || chosen === road.to ? 20 : 5 }] : [];
  }), [placed, chosen]);

  // First the whole drawing, then the followed place, always in this order.
  const ready = useRef<Layout | null>(null);
  useEffect(() => {
    if (!placed || !visible) return;
    const center = (duration: number) => {
      const node = follow ? flow.current?.getInternalNode(follow) : undefined;
      if (!node || !flow.current) return;
      const { x, y } = node.internals.positionAbsolute;
      void flow.current.setCenter(x + (node.width ?? 100) / 2, y + (node.height ?? 36) / 2, { zoom: Math.max(0.85, flow.current.getZoom()), duration });
    };
    if (ready.current === placed.layout) {
      center(window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 500);
      return;
    }
    const wait = window.setTimeout(() => {
      ready.current = placed.layout;
      void flow.current?.fitView({ padding: "24px", maxZoom: 1.3, minZoom: 0.3, duration: 0 }).then(() => center(0));
    }, 30);
    return () => window.clearTimeout(wait);
  }, [placed, visible, follow]);

  const shared = useMemo<Shared>(() => ({ ...painted, chosen, choose }), [painted, chosen, choose]);
  if (failed) return <p role="alert" className="p-4">The map could not be drawn. The list view shows the same information.</p>;
  return (
    <div ref={box} className={`relative ${className}`} role="region" aria-label={label} data-ready={placed?.drawing === drawing}>
      {!placed && <p role="status" className="absolute inset-0 p-6 text-pencil">Drawing the map…</p>}
      <Look.Provider value={shared}>
        {visible && <ReactFlow<BoxNode, RoadEdge>
          nodes={nodes} edges={edges} nodeTypes={nodeTypes} edgeTypes={edgeTypes} onInit={(instance) => { flow.current = instance; }}
          nodesDraggable={false} nodesConnectable={false} nodesFocusable={false} edgesFocusable={false} elementsSelectable={false}
          minZoom={0.2} maxZoom={2} zIndexMode="manual" onlyRenderVisibleElements={nodes.length > 80} disableKeyboardA11y
        >
          <Background variant={BackgroundVariant.Cross} gap={56} size={7} color="var(--grid)" />
          <Controls showInteractive={false} position="bottom-left" />
          <svg className="absolute h-0 w-0" aria-hidden>
            <defs>{([["plain", "--pencil"], ["strong", "--water"], ["break", "--flare"]] as const).map(([name, colour]) => (
              <marker key={name} id={`tip-${name}`} viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto">
                <path d="M0 0.8 L7.5 4 L0 7.2z" fill={`var(${colour})`} />
              </marker>))}
            </defs>
          </svg>
        </ReactFlow>}
      </Look.Provider>
    </div>
  );
}

/** Build a small drawing from a few places in the code, grouped by file. */
export function drawPlaces(places: { id: string; name: string; file: string; kind: string }[], links: { from: string; to: string; certain: boolean }[]): Drawing {
  const boxes = new Map<string, Box>();
  const base = { state: "unknown" as const, counted: false };
  for (const place of places) {
    if (boxes.has(place.id)) continue;
    const loose = place.kind === "endpoint" || place.kind === "entry" || place.kind === "file" || place.kind === "package" || !place.file;
    const file = `in:${place.file}`;
    if (!loose && !boxes.has(file)) boxes.set(file, { ...base, id: file, label: place.file, kind: "file", group: true, level: "file" });
    boxes.set(place.id, { ...base, id: place.id, label: place.name, kind: place.kind, group: false, level: "item", parent: loose ? undefined : file, title: `${place.name} (${place.file})`, last: place.kind === "endpoint" || undefined });
  }
  const roads = new Map<string, Road>();
  for (const { from, to, certain } of links) {
    if (from === to || !boxes.has(from) || !boxes.has(to)) continue;
    const id = `${from}>${to}`;
    const known = roads.get(id);
    if (known) known.certain ||= certain;
    else roads.set(id, { id, from, to, certain });
  }
  return { boxes: [...boxes.values()], roads: [...roads.values()] };
}
