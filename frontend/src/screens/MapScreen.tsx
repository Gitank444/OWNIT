import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Atlas, Legend } from "../components/Atlas";
import { Icon } from "../components/Icon";
import { NodePanel } from "../components/NodePanel";
import { Dot, Empty, Problem, STATE_NAMES, StateLabel, StateMark, Title } from "../components/ui";
import { projectUrl, type State } from "../lib/api";
import { combine, type MapView, type ProjectMap, type Province } from "../lib/mapModel";
import { nextMove, useProject } from "../lib/project";
import { go, link } from "../lib/router";
import { useBeside } from "../lib/wide";
import { JobProgress, useJob } from "./Start";

const STATES: State[] = ["unknown", "seen", "practised", "owned"];

export function MapScreen({ params }: { params: URLSearchParams }) {
  const { summary, map, reload } = useProject();
  const beside = useBeside();
  const details = useRef<HTMLElement>(null);
  const refresh = useJob(reload);
  const chosen = params.get("node");
  const [view, setView] = useState<MapView>({ opened: [], tests: false, services: true, list: true });
  const [filter, setFilter] = useState<State | "all">("all");
  const [list, setList] = useState(false);
  const show = useCallback((id: string | null) => go(link(summary.id, "map", id ? { node: id } : {})), [summary.id]);
  // A chosen place is always drawn, even in a folded folder.
  const node = chosen ? map.byId.get(chosen) : undefined;
  const need = node?.file && !(node.test && !view.tests) ? node.file : "";
  const drawn = useMemo<MapView>(() => ({ ...view, need: need ? [need] : [] }), [view, need]);
  const choose = useCallback((id: string) => {
    const folder = /^(?:folder|rest):(.*)$/.exec(id)?.[1];
    if (id === "rest:folders") setList(true);
    else if (folder !== undefined) setView((v) => ({ ...v, opened: [...v.opened.filter((f) => f !== folder), folder].slice(-3) }));
    else show(id);
  }, [show, setList, setView]);
  // Below each other, the details of a chosen file open above the map: go there.
  useEffect(() => { if (chosen && !beside) details.current?.scrollIntoView({ block: "start" }); }, [chosen, beside]);
  const fits = useCallback((p: Province) => filter === "all" || (p.counted && (p.kind === "file" ? map.states(p.id).includes(filter) : p.state === filter)), [filter, map]);

  if (map.files.length === 0) return <Empty title="There is no Python here"><p>OwnIt maps Python files, and this project has none.</p><a className="btn btn-go" href="#/">Open another project</a></Empty>;
  const tools = (
    <>
      <Search map={map} choose={(id) => { if (map.byId.get(id)?.test) setView((v) => ({ ...v, tests: true })); show(id); }} />
      <button className="btn btn-small" aria-pressed={list} onClick={() => setList(!list)}><Icon name="list" size={16} />List</button>
      <details className="relative" onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) e.currentTarget.open = false; }}>
        <summary className="btn btn-small list-none">Show{filter !== "all" && `: ${STATE_NAMES[filter].toLowerCase()}`}</summary>
        <div className="panel absolute z-20 mt-1.5 w-64 space-y-3 p-4 text-small shadow-[0_10px_24px_-12px_var(--ink)]">
          <label className="block font-semibold">Files that are
            <select className="field mt-1 font-normal" value={filter} onChange={(e) => setFilter(e.target.value as State | "all")}>
              <option value="all">in any state</option>{STATES.map((s) => <option key={s} value={s}>{STATE_NAMES[s].toLowerCase()}</option>)}
            </select>
          </label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={view.tests} onChange={(e) => setView({ ...view, tests: e.target.checked })} />Tests</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={view.services} onChange={(e) => setView({ ...view, services: e.target.checked })} />Outside services</label>
        </div>
      </details>
      {view.opened.length > 0 && <button className="btn btn-small" onClick={() => setView({ ...view, opened: [] })}>Fold folders</button>}
    </>
  );
  return (
    <div className="grid lg:h-full lg:grid-cols-[minmax(0,1fr)_21rem] xl:grid-cols-[minmax(0,1fr)_25rem]">
      {!beside && !chosen && <div className="space-y-3 p-4 pb-5"><Start /><button className="text-small font-semibold underline" onClick={() => details.current?.scrollIntoView({ block: "start" })}>Skip the map: islands and requests</button></div>}
      <section aria-label="Your project" className={`flex min-h-0 min-w-0 flex-col bg-sea ${chosen ? "max-lg:order-2" : ""}`}>
        {(refresh.job || refresh.error) && <div className="p-4 pb-0">{refresh.job ? <JobProgress job={refresh.job} cancel={refresh.cancel} stopping={refresh.stopping} /> : <Problem text={refresh.error!} />}</div>}
        {list
          ? <><div className="flex flex-wrap items-center gap-2 px-4 pt-3 pb-1">{tools}</div><ListView map={map} view={view} filter={filter} choose={show} chosen={chosen} /></>
          : <Atlas map={map} view={drawn} label="Map of your project. The list has the same content." chosen={chosen} choose={choose} fits={filter === "all" ? undefined : fits} tools={tools} className="flex-1"
            legend={<Legend>{chosen
              ? <><span className="inline-flex items-center gap-1.5"><Line />sure link</span><span className="inline-flex items-center gap-1.5"><Line dash />possible link</span><span className="text-muted">Choose the file again to see its functions</span></>
              : STATES.map((s) => <StateLabel key={s} state={s} hue="teal" />)}</Legend>} />}
      </section>
      <aside ref={details} className="min-h-0 scroll-mt-16 border-rule bg-card lg:overflow-y-auto lg:border-l" aria-label="Details">
        {chosen ? <NodePanel key={chosen} id={chosen} choose={show} close={() => show(null)} />
          : <Overview start={beside} again={summary.kind === "demo" ? undefined : () => refresh.start(projectUrl(summary.id, "/refresh"))} busy={refresh.job !== null} />}
      </aside>
    </div>
  );
}

const Line = ({ dash = false }) => <svg width="30" height="6" aria-hidden><path d="M1 3h28" stroke="var(--ink)" strokeWidth="2.6" strokeDasharray={dash ? "6 5" : undefined} /></svg>;

function Search({ map, choose }: { map: ProjectMap; choose: (id: string) => void }) {
  const [text, setText] = useState("");
  const [at, setAt] = useState(0);
  const found = useMemo(() => map.search(text), [map, text]);
  const pick = (id: string) => { setText(""); setAt(0); choose(id); };
  const active = found[at];
  return (
    <div className="relative w-full sm:w-56" onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setText(""); }}>
      <Icon name="search" size={16} className="pointer-events-none absolute top-2.5 left-2.5 text-muted" />
      <input className="field min-h-[2.15rem]! pl-8! text-small" placeholder="Find a name" aria-label="Search the project" role="combobox" aria-expanded={found.length > 0} aria-controls="found" autoComplete="off"
        aria-activedescendant={active ? `found-${at}` : undefined} value={text} onChange={(e) => { setText(e.target.value); setAt(0); }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") { e.preventDefault(); setAt(Math.min(at + 1, found.length - 1)); }
          if (e.key === "ArrowUp") { e.preventDefault(); setAt(Math.max(at - 1, 0)); }
          if (e.key === "Enter" && active) pick(active.id);
          if (e.key === "Escape") setText("");
        }} />
      {text.trim() && (
        <ul id="found" role="listbox" aria-label="Results" className="panel absolute z-20 mt-1.5 max-h-96 w-full min-w-72 overflow-y-auto p-1.5 shadow-[0_10px_24px_-12px_var(--ink)]">
          {found.length === 0 && <li className="px-3 py-2 text-muted">No name like this in the project.</li>}
          {found.map((n, i) => (
            <li key={n.id} id={`found-${i}`} role="option" aria-selected={i === at} className="flex cursor-pointer items-center gap-2.5 rounded-[6px] px-2.5 py-1.5 hover:bg-quiet aria-selected:bg-quiet"
              onMouseDown={(e) => { e.preventDefault(); pick(n.id); }}>
              <Dot hue={n.file ? map.hueOf(n.id) : "none"} /><span className="min-w-0"><span className="block truncate font-semibold">{n.name}</span>{n.kind !== "file" && <span className="block truncate text-tiny text-muted">{n.kind} {n.file && `in ${n.file}`}</span>}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function ListView({ map, view, filter, choose, chosen }: { map: ProjectMap; view: MapView; filter: State | "all"; choose: (id: string) => void; chosen: string | null }) {
  const fits = (id: string) => filter === "all" || map.items(id).some((n) => n.core && n.state === filter);
  const lands = map.lands.map((l) => ({ ...l, files: l.files.filter((f) => (view.tests || !f.test) && fits(f.id)) })).filter((l) => l.files.length > 0);
  const services = view.services ? map.data.nodes.filter((n) => n.kind === "package" && n.service) : [];
  const total = lands.reduce((sum, l) => sum + l.files.length, 0);
  const row = "min-w-0 text-left font-semibold break-words underline-offset-3 hover:underline aria-[current=true]:underline";
  return (
    <div className="min-h-0 flex-1 space-y-4 p-4 lg:overflow-y-auto">
      {lands.length === 0 && <p>No file is in this state.</p>}
      {lands.map((land) => (
        <section key={land.folder} data-hue={land.hue} className="rounded-panel border-2 border-full bg-tint p-4">
          <div className="flex items-baseline justify-between gap-3"><h2 className="min-w-0 break-words">{land.name}</h2>{land.core > 0 && <span className="text-small font-semibold whitespace-nowrap">{land.owned} of {land.core} owned</span>}</div>
          <ul className="mt-2 grid gap-1.5 xl:grid-cols-2">
            {land.files.map((file) => {
              const items = map.items(file.id), states = map.states(file.id);
              return (
                <li key={file.id} className="rounded-box bg-card px-3 py-2">
                  <div className="flex items-center gap-2">{states.length > 0 && <StateMark state={combine(states)} size={16} />}
                    <button className={row} aria-current={chosen === file.id} onClick={() => choose(file.id)}>{file.id.slice(land.folder.length)}</button>
                    <span className="sr-only">{states.length > 0 && STATE_NAMES[combine(states)]}</span></div>
                  {items.length > 0 && <details open={total < 12} className="text-small"><summary className="text-muted">{items.length} {items.length === 1 ? "function" : "functions"}</summary>
                    <ul className="mt-1 space-y-1">
                      {items.map((n) => <li key={n.id} className="flex items-center gap-2">{n.core && <StateMark state={n.state} size={14} />}<button className={row} aria-current={chosen === n.id} onClick={() => choose(n.id)}>{n.name}</button>{n.core && <span className="text-tiny whitespace-nowrap text-muted">{STATE_NAMES[n.state]}</span>}</li>)}
                    </ul></details>}
                </li>
              );
            })}
          </ul>
        </section>
      ))}
      {services.length > 0 && <section className="panel p-4"><h2>Outside services</h2><ul className="mt-1.5 flex flex-wrap gap-x-5 gap-y-1">{services.map((s) => <li key={s.id}><button className={row} onClick={() => choose(s.id)}>{s.name}</button> <span className="text-small text-muted">{s.service}</span></li>)}</ul></section>}
    </div>
  );
}

/** The one next step, and a real secret if there is one. On a phone this stands above the map. */
function Start() {
  const { summary, map } = useProject();
  const move = nextMove({ summary, map });
  const secrets = summary.secrets.filter((s) => !s.test);
  return (
    <>
      <div className="next"><Title>{move.title}</Title><p className="mt-1.5">{move.why}</p><a className="btn" href={move.href}>{move.button}</a></div>
      {secrets.length > 0 && (
        <section className="flex gap-3 rounded-box border-[1.5px] border-fail p-3.5" aria-label="Secret in the code">
          <Icon name="secret" size={20} className="mt-0.5 text-fail" />
          <div className="min-w-0"><h2 className="text-base!">A secret seems to be in the code</h2>
            <p className="text-small">{secrets.slice(0, 3).map((s) => <code key={`${s.file}${s.line}`} className="mr-2">{s.file}:{s.line}</code>)}{secrets.length > 3 && `and ${secrets.length - 3} more. `}OwnIt hides its value everywhere.</p></div>
        </section>
      )}
    </>
  );
}

function Overview({ start, again, busy }: { start: boolean; again?: () => void; busy: boolean }) {
  const { summary, map } = useProject();
  const { counts, calls, ownership } = summary;
  const unclear = calls.unresolved ?? 0;
  const testKeys = summary.secrets.filter((s) => s.test);
  const lands = map.lands.filter((l) => l.core > 0);
  const requests = [...summary.entries].filter((e) => e.kind === "endpoint").sort((a, b) => Number(b.id === summary.watch) - Number(a.id === summary.watch) || b.stops - a.stops);
  const [all, setAll] = useState(false);
  return (
    <div className="space-y-6 p-4 lg:p-5">
      {start && <Start />}
      {lands.length > 0 && (
        <section>
          <h2>Your islands</h2>
          <ul className="mt-2">
            {lands.map((l) => (
              <li key={l.folder} data-hue={l.hue} className="flex items-center gap-2.5 border-t border-rule py-2">
                <Dot hue={l.hue} /><span className="min-w-0 flex-1 break-words">{l.name}</span>
                {l.owned === l.core && <Icon name="check" size={16} weight={3} className="text-full" />}<span className="text-muted tabular-nums">{l.owned} of {l.core}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
      {requests.length > 0 && (
        <section><h2>Requests to watch</h2>
          <ul className="mt-2 flex flex-wrap gap-1.5">
            {requests.slice(0, all ? undefined : 5).map((e) => <li key={e.id}><a className="block rounded-[7px] border-[1.5px] border-quiet-line px-2.5 py-1 text-small font-semibold break-all no-underline hover:border-ink hover:bg-quiet" href={link(summary.id, "flow", { entry: e.id })}>{e.name}</a></li>)}
            {requests.length > 5 && !all && <li><button className="rounded-[7px] border-[1.5px] border-quiet-line px-2.5 py-1 text-small font-semibold hover:bg-quiet" onClick={() => setAll(true)} aria-label={`Show ${requests.length - 5} more requests`}>+{requests.length - 5}</button></li>}
          </ul></section>
      )}
      <div className="space-y-2 border-t border-rule pt-4 text-small">
        <details><summary className="font-semibold">How your score works</summary>
          <p className="mt-1.5">{ownership.core > 0 ? `OwnIt picked the ${ownership.core} functions that matter most. More important ones count more. A function is yours after correct answers to two different kinds of question. You own ${ownership.counts.owned} so far.` : "This project has too little code to build fair questions, so there is no score."}</p>
        </details>
        {testKeys.length > 0 && <details><summary className="font-semibold">Keys in test files ({testKeys.length})</summary>
          <p className="mt-1.5">Keys in tests are usually made up. Check that none of these is real. OwnIt hides their values.</p>
          <ul className="mt-1.5 max-h-48 space-y-1 overflow-y-auto" tabIndex={0} aria-label="Keys in test files">{testKeys.map((s, i) => <li key={i}><code className="break-all">{s.file}:{s.line}</code></li>)}</ul>
        </details>}
        <details><summary className="font-semibold">What OwnIt could not see</summary>
          <ul className="mt-1.5 list-disc space-y-1 pl-5">
            {unclear > 0 && <li>{unclear} {unclear === 1 ? "call goes" : "calls go"} somewhere we cannot tell. No question depends on {unclear === 1 ? "it" : "them"}.</li>}
            {summary.errors.map((e) => <li key={e.file}><code>{e.file}</code> could not be read: {e.message}{e.line ? ` (line ${e.line})` : ""}</li>)}
            {summary.notices.map((n) => <li key={n}>{n}</li>)}
            {summary.not_analysed.length > 0 && <li>Not analysed: {summary.not_analysed.slice(0, 5).map((o) => `${o.files} ${o.language}`).join(", ")} {summary.not_analysed.length > 5 ? "and more" : ""}.</li>}
            {unclear === 0 && summary.errors.length + summary.notices.length + summary.not_analysed.length === 0 && <li>Nothing. Every file and call was clear.</li>}
          </ul>
        </details>
        <p className="text-muted">{counts.files} Python {counts.files === 1 ? "file" : "files"}, {counts.functions} {counts.functions === 1 ? "function" : "functions"}, {counts.endpoints} {counts.endpoints === 1 ? "endpoint" : "endpoints"}.</p>
        {again && <button className="btn btn-small" disabled={busy} onClick={again}>Read the code again</button>}
      </div>
    </div>
  );
}
