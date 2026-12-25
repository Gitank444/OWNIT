import { useCallback, useMemo, useState } from "react";
import { Canvas } from "../components/Canvas";
import { NodePanel } from "../components/NodePanel";
import { Loading, Problem, STATE_NAMES, StateLabel, StateMark, Title } from "../components/ui";
import { projectUrl, useData, type MapData, type State } from "../lib/api";
import { ProjectMap, combine, type MapView } from "../lib/mapModel";
import { useProject } from "../lib/project";
import { go, link } from "../lib/router";
import { JobProgress, useJob } from "./Start";

const STATES: State[] = ["unknown", "seen", "practised", "owned"];

export function MapScreen({ params }: { params: URLSearchParams }) {
  const { summary, reload: reloadSummary } = useProject();
  const { data, error, reload } = useData<MapData>(projectUrl(summary.id, "/map"));
  const refresh = useJob(() => { reload(); reloadSummary(); });
  const chosen = params.get("node");
  const map = useMemo(() => (data ? new ProjectMap(data) : null), [data]);
  const [view, setView] = useState<MapView>({ opened: [], closed: [], files: [], tests: false, services: true, state: "all" });
  const [list, setList] = useState(() => window.innerWidth < 760);
  const drawing = useMemo(() => map?.draw(view), [map, view]);
  const show = useCallback((id: string | null) => go(link(summary.id, "map", id ? { node: id } : {})), [summary.id]);

  const toggleFolder = (folder: string, open: boolean) => setView((v) => ({
    ...v, opened: open ? [...v.opened.filter((f) => f !== folder), folder].slice(-4) : v.opened.filter((f) => f !== folder),
    closed: open ? v.closed.filter((f) => f !== folder) : [...v.closed, folder],
    files: open ? v.files : v.files.filter((f) => map?.folderOf(f) !== folder),
  }));
  const openFile = (file: string, open = true) => setView((v) => ({ ...v, files: open ? [...v.files.filter((f) => f !== file), file].slice(-3) : v.files.filter((f) => f !== file) }));
  const choose = (id: string) => {
    const box = drawing?.boxes.find((b) => b.id === id);
    if (id.startsWith("folder:")) return toggleFolder(id.slice(7), !box?.group);
    if (id.startsWith("rest:")) return setList(true);
    if (box?.kind === "file") openFile(id, !box.group);
    show(id);
  };
  const reveal = (id: string) => {
    const node = map?.byId.get(id);
    if (node?.file && map) {
      setView((v) => ({ ...v, state: "all", tests: v.tests || node.test, closed: v.closed.filter((f) => f !== map.folderOf(node.file)), opened: [...v.opened.filter((f) => f !== map.folderOf(node.file)), map.folderOf(node.file)].slice(-4) }));
      if (node.kind === "function" || node.kind === "graph") openFile(node.file);
    }
    show(id);
  };

  if (error) return <div className="p-6"><Problem text={error} retry={reload} /></div>;
  if (!map || !drawing) return <Loading text="Drawing your map" />;
  if (map.files.length === 0) return <div className="p-6"><Problem text="There are no Python files to draw in this project."><a className="btn btn-small" href="#/">Open another project</a></Problem></div>;
  const next = summary.next;
  return (
    <div className="flex h-full flex-col">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3 border-b border-line px-4 py-3">
        <div className="min-w-64 flex-1">
          <h1 className="text-xl!">{next.title}</h1>
          <p className="text-sm text-pencil">{next.why}</p>
        </div>
        <a className="btn btn-main" href={link(summary.id, next.screen)}>{next.screen === "practice" ? "Start practice" : next.screen === "flow" ? "Watch a request" : next.screen === "break" ? "Break something" : "Start"}</a>
      </div>
      {(refresh.job || refresh.error) && <div className="p-4">{refresh.job ? <JobProgress job={refresh.job} /> : <Problem text={refresh.error!} />}</div>}
      <div className="grid min-h-0 flex-1 lg:grid-cols-[minmax(0,1fr)_auto]">
        <section aria-label="Your project" className="flex min-h-0 min-w-0 flex-col">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-line bg-sheet px-4 py-2 text-sm">
            <Search map={map} choose={reveal} />
            <div role="group" aria-label="View" className="flex">
              <button className="btn btn-small" aria-pressed={!list} onClick={() => setList(false)}>Map</button>
              <button className="btn btn-small -ml-px" aria-pressed={list} onClick={() => setList(true)}>List</button>
            </div>
            <label className="flex items-center gap-1.5">Show
              <select className="border border-pencil bg-sheet px-1 py-1" value={view.state} onChange={(e) => setView({ ...view, state: e.target.value as MapView["state"] })}>
                <option value="all">everything</option>{STATES.map((s) => <option key={s} value={s}>{STATE_NAMES[s].toLowerCase()}</option>)}
              </select>
            </label>
            <label className="flex items-center gap-1.5"><input type="checkbox" checked={view.tests} onChange={(e) => setView({ ...view, tests: e.target.checked })} />Tests</label>
            <label className="flex items-center gap-1.5"><input type="checkbox" checked={view.services} onChange={(e) => setView({ ...view, services: e.target.checked })} />Outside services</label>
            {summary.kind !== "demo" && <button className="btn btn-quiet btn-small ml-auto" disabled={refresh.job !== null} onClick={() => refresh.start(projectUrl(summary.id, "/refresh"))}>Read the code again</button>}
          </div>
          {drawing.boxes.length === 0 ? <p className="p-6">Nothing matches this filter. <button className="btn btn-small" onClick={() => setView({ ...view, state: "all" })}>Show everything</button></p>
            : list ? <ListView map={map} view={view} choose={show} chosen={chosen} />
              : <Canvas drawing={drawing} label="Map of your project. The list view has the same content." land chosen={map.boxFor(chosen, drawing)} choose={choose} className="min-h-[60vh] flex-1 lg:min-h-0" />}
          <Legend />
        </section>
        <aside className="min-h-0 overflow-y-auto border-line bg-paper lg:w-[23rem] lg:border-l xl:w-[26rem]" aria-label="Details">
          {chosen ? <NodePanel key={chosen} id={chosen} choose={reveal} close={() => show(null)} /> : <Overview />}
        </aside>
      </div>
    </div>
  );
}

function Search({ map, choose }: { map: ProjectMap; choose: (id: string) => void }) {
  const [text, setText] = useState("");
  const [at, setAt] = useState(0);
  const found = useMemo(() => map.search(text), [map, text]);
  const pick = (id: string) => { setText(""); setAt(0); choose(id); };
  const active = found[at];
  return (
    <div className="relative w-full sm:w-60" onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setText(""); }}>
      <input className="field min-h-9!" placeholder="Search names" aria-label="Search the project" role="combobox" aria-expanded={found.length > 0} aria-controls="found" autoComplete="off"
        aria-activedescendant={active ? `found-${at}` : undefined} value={text} onChange={(e) => { setText(e.target.value); setAt(0); }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") { e.preventDefault(); setAt(Math.min(at + 1, found.length - 1)); }
          if (e.key === "ArrowUp") { e.preventDefault(); setAt(Math.max(at - 1, 0)); }
          if (e.key === "Enter" && active) pick(active.id);
          if (e.key === "Escape") setText("");
        }} />
      {text.trim() && (
        <ul id="found" role="listbox" aria-label="Results" className="absolute z-30 mt-1 w-full min-w-72 border border-ink bg-sheet shadow-[3px_3px_0_var(--line)]">
          {found.length === 0 && <li className="px-3 py-2 text-pencil">No name like this in the project.</li>}
          {found.map((n, i) => (
            <li key={n.id} id={`found-${i}`} role="option" aria-selected={i === at} className="cursor-pointer px-3 py-1.5 hover:bg-water-soft aria-selected:bg-water-soft"
              onMouseDown={(e) => { e.preventDefault(); pick(n.id); }}>
              <span className="block font-mono text-[13px]">{n.name}</span>{n.kind !== "file" && <span className="text-xs text-pencil">{n.kind} {n.file && `in ${n.file}`}</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Legend() {
  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-line bg-sheet px-4 py-2 text-[13px]" aria-label="Legend" role="group">
      {STATES.map((s) => <StateLabel key={s} state={s} />)}
      <span className="inline-flex items-center gap-1.5"><svg width="30" height="6" aria-hidden><path d="M0 3h30" stroke="var(--ink)" strokeWidth="1.6" /></svg>certain link</span>
      <span className="inline-flex items-center gap-1.5"><svg width="30" height="6" aria-hidden><path d="M0 3h30" stroke="var(--ink)" strokeWidth="1.6" strokeDasharray="5 4" /></svg>possible link</span>
      <span className="text-pencil">No circle: not part of the score</span>
    </div>
  );
}

function ListView({ map, view, choose, chosen }: { map: ProjectMap; view: MapView; choose: (id: string) => void; chosen: string | null }) {
  const files = map.files.filter((f) => (view.tests || !f.test) && (view.state === "all" || map.items(f.id).some((n) => n.core && n.state === view.state)));
  const folders = [...new Set(files.map((f) => map.folderOf(f.id)))].sort();
  const services = view.services ? map.data.nodes.filter((n) => n.kind === "package" && n.service) : [];
  const row = "text-left font-mono text-[13px] hover:text-water aria-[current=true]:text-water aria-[current=true]:underline";
  return (
    <div className="min-h-0 flex-1 overflow-y-auto p-4">
      {folders.map((folder) => (
        <section key={folder} className="mb-5">
          <h2 className="font-mono! text-sm! text-pencil">{folder || "(top folder)"}</h2>
          <ul className="mt-1 space-y-1 border-l border-line pl-4">
            {files.filter((f) => map.folderOf(f.id) === folder).map((file) => {
              const items = map.items(file.id);
              const states = map.states(file.id);
              return (
                <li key={file.id}>
                  <details open={files.length < 12}>
                    <summary className="cursor-pointer"><span className="inline-flex items-center gap-2 align-middle">{states.length > 0 && <StateMark state={combine(states)} />}
                      <button className={row} aria-current={chosen === file.id} onClick={(e) => { e.preventDefault(); choose(file.id); }}>{file.id.slice(folder.length)}</button>
                      <span className="text-xs text-pencil">{items.length} {items.length === 1 ? "function" : "functions"}{states.length > 0 && `, ${states.filter((s) => s === "owned").length} of ${states.length} core owned`}</span></span></summary>
                    <ul className="ml-6 mt-1 space-y-1">
                      {items.map((n) => <li key={n.id} className="flex items-center gap-2">{n.core && <StateMark state={n.state} />}<button className={row} aria-current={chosen === n.id} onClick={() => choose(n.id)}>{n.name}</button>{n.core && <span className="text-xs text-pencil">{STATE_NAMES[n.state]}</span>}</li>)}
                    </ul>
                  </details>
                </li>
              );
            })}
          </ul>
        </section>
      ))}
      {services.length > 0 && <section><h2 className="text-sm! text-pencil">Outside services</h2><ul className="mt-1 pl-4">{services.map((s) => <li key={s.id}><button className={row} onClick={() => choose(s.id)}>{s.name}</button> <span className="text-xs text-pencil">{s.service}</span></li>)}</ul></section>}
    </div>
  );
}

function Overview() {
  const { summary } = useProject();
  const { counts, calls, ownership } = summary;
  const unclear = calls.unresolved ?? 0;
  return (
    <div className="space-y-5 p-4">
      <Title sub="Choose anything on the map to see what it does and what depends on it."><span className="text-xl">What is on this map</span></Title>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-1 border-y border-line py-3">
        {([["Python files", counts.files], ["Functions", counts.functions], ["Endpoints", counts.endpoints], ["Outside packages", counts.packages]] as const).map(([k, v]) => <div key={k} className="flex justify-between"><dt className="text-pencil">{k}</dt><dd className="font-mono">{v}</dd></div>)}
      </dl>
      <section>
        <h3>How your score works</h3>
        <p className="mt-1 text-sm">{ownership.core > 0 ? `OwnIt picked the ${ownership.core} functions that matter most. More important ones count more. A function is yours after correct answers to two different kinds of question. You own ${ownership.counts.owned} so far.` : "This project has too little code to build fair questions, so there is no score."}</p>
      </section>
      {summary.entries.some((e) => e.kind === "endpoint") && (
        <section><h3>Endpoints</h3><ul className="mt-1 space-y-1">{summary.entries.filter((e) => e.kind === "endpoint").slice(0, 12).map((e) => <li key={e.id}><a className="font-mono text-[13px]" href={link(summary.id, "flow", { entry: e.id })}>{e.name}</a></li>)}</ul></section>
      )}
      {(unclear > 0 || summary.errors.length > 0 || summary.notices.length > 0 || summary.not_analysed.length > 0 || summary.secrets.length > 0) && (
        <section className="text-sm">
          <h3>What OwnIt could not see</h3>
          <ul className="mt-1 list-disc space-y-1 pl-5">
            {unclear > 0 && <li>{unclear} {unclear === 1 ? "call goes" : "calls go"} somewhere we cannot tell. No question depends on {unclear === 1 ? "it" : "them"}.</li>}
            {summary.errors.map((e) => <li key={e.file}><code>{e.file}</code> could not be read: {e.message}{e.line ? ` (line ${e.line})` : ""}</li>)}
            {summary.notices.map((n) => <li key={n}>{n}</li>)}
            {summary.not_analysed.length > 0 && <li>Not analysed: {summary.not_analysed.slice(0, 5).map((o) => `${o.files} ${o.language}`).join(", ")} {summary.not_analysed.length > 5 ? "and more" : ""}.</li>}
          </ul>
          {summary.secrets.length > 0 && <p className="mt-3 border-l-4 border-flare pl-3">A secret seems to be written in the code: {summary.secrets.slice(0, 3).map((s) => <code key={`${s.file}${s.line}`} className="mr-2">{s.file}:{s.line}</code>)} OwnIt hides its value everywhere.</p>}
        </section>
      )}
    </div>
  );
}
