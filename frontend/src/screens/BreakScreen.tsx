import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Atlas, Legend, type Mark, type Paint, type Way } from "../components/Atlas";
import { Icon } from "../components/Icon";
import { Trail, type Stop } from "../components/Trail";
import { Chain, Code, Dot, Empty, FromCode, Loading, Note, Problem, STATE_NAMES, Title } from "../components/ui";
import { messageOf, post, projectUrl, query, useData, type Affected, type BreakResult, type BreakTargets, type NodeDetail, type Scenario } from "../lib/api";
import type { MapView, ProjectMap } from "../lib/mapModel";
import { useProject } from "../lib/project";
import { useWide } from "../lib/wide";
import { go, link } from "../lib/router";

const SCENARIOS: Record<Scenario, { name: string; says: string }> = {
  crash: { name: "It raises an error", says: "raises an error every time it runs" },
  delete: { name: "Someone deletes it", says: "is deleted, and nothing else changes" },
  signature: { name: "It gets a new required parameter", says: "gets a new required parameter, and no call is updated" },
};
const NOTHING = "none";
type Target = BreakTargets["targets"][number];

export function BreakScreen({ params }: { params: URLSearchParams }) {
  const { summary } = useProject();
  const { data, error, reload } = useData<BreakTargets>(projectUrl(summary.id, "/break"));
  if (error) return <div className="p-6"><Problem text={error} retry={reload} /></div>;
  if (!data) return <Loading />;
  if (data.targets.length === 0 || data.options.length === 0) {
    return <Empty icon="break" title="Nothing to break here"><p>This project has no endpoint and no script that we could watch fail.</p><a className="btn btn-go" href={link(summary.id, "practice")}>Go to practice</a></Empty>;
  }
  const target = data.targets.find((t) => t.id === params.get("target"));
  if (!target) return <Choose data={data} file={params.get("file")} />;
  const scenario = target.scenarios.find((s) => s === params.get("how")) ?? target.scenarios[0]!;
  return <Attempt key={`${target.id}|${scenario}`} data={data} target={target} scenario={scenario} />;
}

/** The map on the left, what to do on the right. The same places on every screen with a map. */
export function MapAndPanel({ map, panel }: { map: React.ReactNode; panel: React.ReactNode }) {
  const wide = useWide();
  return (
    <div className="grid lg:h-full lg:grid-cols-[minmax(0,1fr)_21rem] xl:grid-cols-[minmax(0,1fr)_25rem]">
      {wide && <div className="flex min-h-0 min-w-0 flex-col max-lg:h-[30rem]">{map}</div>}
      <div className="relative min-h-0 border-rule bg-card lg:overflow-y-auto lg:border-l">{panel}</div>
    </div>
  );
}

const PLAIN: MapView = { opened: [], tests: false, services: true };
const foldersOf = (map: ProjectMap, ids: string[]) => [...new Set(ids.flatMap((id) => map.land(id)?.folder ?? []))];

/** Good first choices: much depends on them, and the answer is not in the question itself. */
function ideas(map: ProjectMap, targets: Target[]): Target[] {
  const handlers = new Set(map.data.edges.filter((e) => e.kind === "handles").map((e) => e.to));
  const good = targets.filter((t) => !handlers.has(t.id));
  const fresh = good.filter((t) => map.byId.get(t.id)?.state !== "owned");
  return [...(fresh.length > 0 ? fresh : good.length > 0 ? good : targets)].sort((a, b) => b.dependents - a.dependents).slice(0, 6);
}

function Choose({ data, file }: { data: BreakTargets; file: string | null }) {
  const { summary, map } = useProject();
  const [text, setText] = useState("");
  const words = text.toLowerCase().trim();
  const here = file ? data.targets.filter((t) => t.file === file) : [];
  const found = words ? data.targets.filter((t) => `${t.name} ${t.file}`.toLowerCase().includes(words)).slice(0, 30) : file ? here : ideas(map, data.targets);
  const choose = useCallback((id: string) => { if (!id.startsWith("rest:") && !id.startsWith("folder:") && !id.startsWith("pkg:")) go(link(summary.id, "break", { file: id })); }, [summary.id]);
  const why = (t: Target) => (t.dependents > 0 ? `${t.dependents} ${t.dependents === 1 ? "function depends" : "functions depend"} on it` : "Started from outside your code");
  return (
    <MapAndPanel
      map={<Atlas map={map} view={PLAIN} label="Map of your project. Choose a file to see what you can break in it." chosen={file} choose={choose} className="flex-1"
        legend={<Legend>Choose a file on the map, or a function from the list</Legend>} />}
      panel={
        <div className="space-y-5 p-4 lg:p-5">
          <Title sub="Pick a function. First you predict the damage, then you see what really fails. Your files are never changed.">Break it</Title>
          <label className="relative block font-semibold">Find a function<Icon name="search" size={17} className="absolute bottom-3.5 left-3 text-muted" />
            <input className="field mt-1 pl-9! font-normal" value={text} onChange={(e) => setText(e.target.value)} autoComplete="off" /></label>
          <section>
            <h2>{words ? `${found.length} found` : file ? `In ${file.split("/").at(-1)}` : "Good places to start"}</h2>
            {found.length === 0 && <p className="mt-2 text-muted">{words ? "No function has this name." : "There is nothing in this file that we could break."}</p>}
            <ul className="mt-2.5 space-y-2">
              {found.map((t) => (
                <li key={t.id} data-hue={map.hueOf(t.id)}><a className="group flex items-center gap-3 rounded-box border-[1.5px] border-full bg-tint px-3.5 py-2.5 no-underline hover:outline-[2.5px] hover:outline-ink" href={link(summary.id, "break", { target: t.id })}>
                  <span className="min-w-0 flex-1"><span className="block font-semibold break-words">{t.name}</span><span className="block text-tiny break-words">{why(t)}</span></span><Icon name="next" /></a></li>
              ))}
            </ul>
            {(file || words) && <a className="btn btn-small mt-3" href={link(summary.id, "break")} onClick={() => setText("")}>Show the good places to start</a>}
          </section>
        </div>
      } />
  );
}

const METHOD = /^(GET|POST|PUT|PATCH|DELETE|WS|HEAD|OPTIONS|ANY) /;

function Attempt({ data, target, scenario }: { data: BreakTargets; target: Target; scenario: Scenario }) {
  const { summary, map, reload } = useProject();
  const detail = useData<NodeDetail>(projectUrl(summary.id, `/node${query({ id: target.id })}`));
  const [picked, setPicked] = useState<string[]>([]);
  const [result, setResult] = useState<BreakResult | null>(null);
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  const list = useRef<HTMLFieldSetElement>(null);
  const toggle = useCallback((id: string) => setPicked((now) => (id === NOTHING ? (now.includes(id) ? [] : [id]) : now.includes(id) ? now.filter((p) => p !== id) : [...now.filter((p) => p !== NOTHING), id])), []);
  const submit = () => {
    setSending(true);
    setError("");
    post<BreakResult>(projectUrl(summary.id, "/break"), { target: target.id, scenario, prediction: picked })
      .then((r) => { setResult(r); reload(); }, (e: unknown) => setError(messageOf(e))).finally(() => setSending(false));
  };
  // The drawing depends only on what everybody can see before the answer: the function and all start points.
  const view = useMemo<MapView>(() => ({ ...PLAIN, keep: foldersOf(map, [target.id, ...data.options.map((o) => o.id)]) }), [map, target, data]);
  // Only the function and your own prediction are marked: the drawing must not give the answer away.
  const paint = useMemo<Paint>(() => {
    const marks = new Map<string, Mark>([[target.id, { tone: "target", text: target.name, words: `${target.name} breaks here` }]]);
    for (const id of picked) if (map.byId.has(id)) marks.set(id, { tone: "said", text: nameOf(map, id), words: "your prediction: fails here" });
    return { quiet: "grey", ways: [], marks };
  }, [map, target, picked]);
  const byFile = useMemo(() => { const m = new Map<string, string[]>(); for (const o of data.options) m.set(o.file, [...(m.get(o.file) ?? []), o.id]); return m; }, [data]);
  const tap = useCallback((id: string) => {
    const here = byFile.get(id) ?? [];
    if (here.length === 1) toggle(here[0]!);
    else if (here.length > 1) list.current?.querySelector<HTMLInputElement>(`input[data-file="${CSS.escape(id)}"]`)?.focus();
  }, [byFile, toggle]);
  if (result) return <Outcome data={data} view={view} result={result} picked={picked} again={() => { setResult(null); setPicked([]); }} />;
  const endpoints = data.options.every((o) => o.kind === "endpoint");
  return (
    <MapAndPanel
      map={<Atlas map={map} view={view} paint={paint} choose={tap} follow={target.id} label="Map of your project with the function you break. Your prediction is marked. The list beside it has the same choices." className="flex-1"
        legend={<Legend><span className="inline-flex items-center gap-1.5 text-fail"><Icon name="break" size={16} weight={2.4} />breaks here</span><span className="inline-flex items-center gap-1.5"><Icon name="flag" size={16} weight={2.4} />your prediction</span></Legend>} />}
      panel={
        <form className="flex min-h-full flex-col" onSubmit={(e) => { e.preventDefault(); submit(); }}>
          <div className="flex-1 space-y-5 p-4 lg:p-5">
            <div><a href={link(summary.id, "break")} className="inline-flex items-center gap-1 text-small font-semibold"><Icon name="back" size={15} />Choose another function</a>
              <Title className="mt-2" sub={<><code>{target.name}</code> {SCENARIOS[scenario].says}. Which {endpoints ? "endpoints" : "start points"} can fail?</>}>Break <span className="break-words">{target.name}</span></Title></div>
            <fieldset disabled={sending} ref={list}>
              <legend className="font-head text-lead font-bold">Tap everything that you think fails</legend>
              <div className="mt-2.5 grid gap-2">
                {data.options.map((o) => {
                  const method = METHOD.exec(o.name)?.[1];
                  return (
                    <label key={o.id} className="ticket" data-hue={map.hueOf(o.id)}>
                      <input type="checkbox" data-file={o.file} aria-label={o.name} checked={picked.includes(o.id)} onChange={() => toggle(o.id)} />
                      <span className="ticket-end">{method ?? <Icon name="play" size={16} />}</span>
                      <span className="min-w-0 flex-1 py-2 font-semibold break-words">{method ? o.name.slice(method.length + 1) : o.name}</span>
                      <span className="ticket-say">{picked.includes(o.id) ? <><Icon name="cross" size={16} weight={3} />fails</> : "works"}</span>
                    </label>
                  );
                })}
                <label className="ticket" data-hue="none"><input type="checkbox" aria-label="Nothing here fails" checked={picked.includes(NOTHING)} onChange={() => toggle(NOTHING)} /><span className="px-3.5 py-2.5 font-semibold">Nothing here fails</span></label>
              </div>
            </fieldset>
            <section>
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2"><h2>Its code</h2><FromCode file={target.file} line={target.line} /></div>
              {detail.data?.code ? <Code block={detail.data.code} className="max-h-72" /> : detail.error ? <Problem text={detail.error} retry={detail.reload} /> : <Loading />}
            </section>
            {target.scenarios.length > 1 && (
              <fieldset><legend className="font-head text-lead font-bold">Change what happens to it</legend>
                <div className="mt-2 space-y-2">
                  {target.scenarios.map((s) => <label key={s} className="pick cursor-pointer"><input type="radio" name="how" checked={s === scenario} onChange={() => go(link(summary.id, "break", { target: target.id, how: s }))} /><span>{SCENARIOS[s].name}</span></label>)}
                </div>
              </fieldset>
            )}
          </div>
          <div className="sticky bottom-0 border-t border-rule bg-card p-4 lg:px-5">
            {error && <div className="mb-3"><Problem text={error} /></div>}
            <button className="btn btn-go w-full text-lead" disabled={picked.length === 0 || sending}><Icon name="break" weight={2.2} />{sending ? "Breaking…" : "Break it"}</button>
            {picked.length === 0 && <p className="mt-1.5 text-center text-small text-muted">Predict first. That is how it sticks.</p>}
          </div>
        </form>
      } />
  );
}

function Outcome({ data, view, result, picked, again }: { data: BreakTargets; view: MapView; result: BreakResult; picked: string[]; again: () => void }) {
  const { summary, map } = useProject();
  const wide = useWide();
  const { impact } = result;
  const affected = useMemo(() => new Map(impact.affected.map((a) => [a.id, a])), [impact]);
  const failing = data.options.filter((o) => affected.has(o.id));
  const missed = data.options.filter((o) => affected.has(o.id) && !picked.includes(o.id));
  const [focus, setFocus] = useState<string | null>((missed[0] ?? failing[0])?.id ?? null);
  const [run, setRun] = useState(0);
  const { paint: whole, seconds } = useMemo(() => spread(data, result, affected), [data, result, affected]);
  const [told, setTold] = useState(false); // first the break spreads, then the result is told
  const [settled, setSettled] = useState(false); // false again while it plays once more
  useEffect(() => {
    const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const timer = window.setTimeout(() => { setTold(true); setSettled(true); }, still ? 0 : seconds * 1000);
    return () => window.clearTimeout(timer);
  }, [seconds, run]);
  // Afterwards the way to the chosen start point stands out.
  const paint = useMemo<Paint>(() => (settled && focus ? { ...whole, ways: whole.ways.map((w) => ({ ...w, delay: 0, dim: w.hit !== focus })) } : whole), [whole, settled, focus]);
  const nothing = failing.length === 0;
  const saidRight = data.options.filter((o) => picked.includes(o.id) === affected.has(o.id)).length;
  const later = impact.affected.filter((a) => a.kind === "file" && !a.test);
  const tests = impact.affected.filter((a) => a.test && a.kind === "function");
  const shown = focus ? affected.get(focus) : undefined;
  const wrong = data.options.length - saidRight;
  return (
    <MapAndPanel
      map={<Atlas key={run} map={map} view={view} paint={paint} label="How the break spreads over your project. The same result is listed beside the map." className="flex-1"
        legend={<Legend><span className="inline-flex items-center gap-1.5 text-fail"><Icon name="cross" size={16} weight={2.8} />fails every time</span><span className="inline-flex items-center gap-1.5"><Icon name="maybe" size={16} weight={2.4} className="text-fail" />can fail</span><span>Grey: keeps working</span>{settled && shown && failing.length > 1 && <span className="break-all">Thick line: the way to {shown.name}</span>}
          <button className="font-bold underline underline-offset-3" onClick={() => { setSettled(false); setRun(run + 1); }}>Play again</button></Legend>} />}
      panel={!told ? (
        <div className="p-5"><Title sub="OwnIt follows every link in your code from this function to the start points.">It breaks…</Title>
          {shown && !wide && <div className="mt-5"><Trail label="How the break spreads" stops={stopsOf(map, impact.target.name, shown)} /></div>}</div>
      ) : (
        <div className="space-y-6 p-4 lg:p-5">
          {result.correct ? (
            <div data-hue={map.hueOf(impact.target.id)} className="cheer flex items-center gap-4 rounded-panel bg-full p-5 text-on">
              <span className="cheer-stamp grid h-14 w-14 flex-none place-items-center rounded-full bg-on text-full"><Icon name="check" size={34} weight={3.4} /></span>
              <Title>{nothing ? "Right. Nothing here fails." : "Exactly right."}</Title>
            </div>
          ) : (
            <Title sub={missed.length > 0 ? <>You did not expect {missed.slice(0, 2).map((m) => m.name).join(" and ")}{missed.length > 2 && ` and ${missed.length - 2} more`}. See below how the error gets there.</> : "Some things you marked keep working. They never reach this function."}>You got {saidRight} of {data.options.length} right.</Title>
          )}
          <Credit result={result} />
          {shown && !wide && <div><Trail label={`How the error reaches ${shown.name}`} stops={stopsOf(map, impact.target.name, shown).map((s) => ({ ...s, delay: 0 }))} /></div>}
          <section>
            <h2>You said, the code says</h2>
            <table className="mt-2 w-full text-left text-small">
              <thead className="sr-only"><tr><th>Start point</th><th>You said</th><th>In the code</th></tr></thead>
              <tbody>
                {[...data.options].sort((a, b) => Number(affected.has(b.id)) - Number(affected.has(a.id))).map((o) => {
                  const hit = affected.get(o.id);
                  const said = picked.includes(o.id);
                  const same = said === Boolean(hit);
                  return (
                    <tr key={o.id} className={`border-t border-rule align-top ${same ? "" : "bg-quiet"}`}>
                      <th scope="row" className="py-2 pr-2 pl-1.5 font-semibold break-all">{hit ? <button className="text-left font-semibold underline aria-pressed:decoration-[3px]" aria-pressed={focus === o.id} onClick={() => setFocus(o.id)}>{o.name}</button> : o.name}</th>
                      <td className="py-2 pr-2">{said ? "fails" : "works"}</td>
                      <td className="py-2 pr-1.5 font-bold">{hit ? <span className="inline-flex items-center gap-1 text-fail"><Icon name={hit.level === "will" ? "cross" : "maybe"} size={15} weight={3} />{hit.level === "will" ? "fails" : "can fail"}</span> : <span className="inline-flex items-center gap-1"><Icon name="check" size={15} weight={2.6} />works</span>}{!same && <span className="block font-medium whitespace-nowrap">{hit ? "you missed this" : "not connected"}</span>}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </section>
          {impact.open.length > 0 && <Note><p className="font-semibold">This list may be incomplete.</p>{impact.open.map((o) => <p key={o} className="text-small">{o}</p>)}</Note>}
          {shown && <section><div className="mb-3 flex flex-wrap items-center justify-between gap-2"><h2 className="break-words">Why {shown.name} {shown.level === "will" ? "fails" : "can fail"}</h2><FromCode /></div><Chain steps={shown.chain} tone="fail" />{shown.why_may && <div className="mt-3"><Note>Not every time: {shown.why_may}.</Note></div>}{shown.when === "startup" && <p className="mt-2 text-small">This happens when the app starts, before any request.</p>}</section>}
          {nothing && <section><h2>Why nothing here fails</h2><p className="mt-1">No start point in this list reaches <code>{impact.target.name}</code> as far as the code shows.</p></section>}
          {(later.length > 0 || tests.length > 0) && <p className="text-small">{later.length > 0 && <>Files that no longer load: {later.map((f) => <code key={f.id} className="mr-2">{f.id}</code>)}</>}{tests.length > 0 && <>{tests.length} {tests.length === 1 ? "test" : "tests"} would notice this.</>}</p>}
          <div className="next"><h2>{result.correct ? "Now a harder one" : "It comes back in Practice"}</h2><p className="mt-1">{result.correct ? "Try a function that more of your code depends on." : `${wrong === 1 ? "One place was" : `${wrong} places were`} different from your prediction. You will be asked again, in another way.`}</p>
            <a className="btn" href={link(summary.id, "break")}>Break another</a></div>
          <div className="flex flex-wrap gap-2">
            {!result.correct && <button className="btn btn-small" onClick={again}>Try this one again</button>}
            <a className="btn btn-small" href={link(summary.id, "practice")}>Go to practice</a>
          </div>
        </div>
      )} />
  );
}

/** What this answer did to the map, in plain words. */
export function Credit({ result }: { result: { correct: boolean; repeat: boolean; changes: BreakResult["changes"]; counts?: boolean } }) {
  const { map } = useProject();
  if (result.counts === false) return <Note><p className="text-small">This one does not change your ownership. Some links are uncertain, or the answer is in the question itself, so it would not be fair proof.</p></Note>;
  if (result.repeat) return <Note>Right, but you saw this answer a moment ago, so it is not proof yet. Answer three other questions, then try it again.</Note>;
  return (
    <>
      {result.changes.map((c) => (
        <p key={c.id} className="flex gap-2.5"><span className="mt-1"><Dot hue={map.hueOf(c.id)} size={16} /></span><span className="min-w-0">
          <strong className="break-words">{c.name}</strong> {c.before === c.after ? <>stays <strong>{STATE_NAMES[c.after].toLowerCase()}</strong>.</> : <>moved from {STATE_NAMES[c.before].toLowerCase()} to <strong>{STATE_NAMES[c.after].toLowerCase()}</strong>.</>}
          {result.correct && c.after === "practised" && " One more correct answer of another kind and you own it."}</span>
        </p>
      ))}
    </>
  );
}

function stopsOf(map: ProjectMap, target: string, hit: Affected): Stop[] {
  return hit.chain.map((s, i) => ({ name: i === 0 ? target : s.id ? nameOf(map, s.id) : s.text, place: `${s.file}:${s.line}`, hue: map.hueOf(s.file), tone: i > 0 && hit.level === "may" ? "may" : "fail", icon: i === 0 ? "break" : undefined, delay: 0.2 + i * 0.4 }));
}

export const nameOf = (map: ProjectMap, id: string) => map.byId.get(id)?.name ?? id;

const PACE = 0.55; // seconds from one place to the next, at most

function spread(data: BreakTargets, { impact }: BreakResult, affected: Map<string, Affected>): { paint: Omit<Paint, "ways"> & { ways: (Way & { hit: string })[] }; seconds: number } {
  const hits = data.options.flatMap((o) => affected.get(o.id) ?? []);
  const deepest = Math.max(0, ...hits.map((h) => h.chain.length - 1));
  const pace = Math.min(PACE, 2.6 / Math.max(1, deepest));
  const marks = new Map<string, Mark>([[impact.target.id, { tone: "target", text: impact.target.name, words: `${impact.target.name} breaks here`, delay: 0 }]]);
  const ways: (Way & { hit: string })[] = [];
  for (const hit of hits) {
    let from = impact.target.id;
    hit.chain.forEach((step, i) => {
      if (!step.id || step.id === from) return;
      const node = step.id === hit.id ? hit : affected.get(step.id);
      const look = node?.level === "may" ? "may" as const : "fail" as const;
      const delay = i * pace;
      ways.push({ hit: hit.id, from, to: step.id, look, turn: i, delay: Math.max(0, delay - pace * 0.75) });
      const known = marks.get(step.id);
      if (!known || (known.delay ?? 0) > delay) marks.set(step.id, { tone: look, text: node?.name ?? step.id, words: `${node?.name ?? step.id} ${look === "fail" ? "fails" : "can fail"}`, delay, door: step.id === hit.id });
      from = step.id;
    });
  }
  return { paint: { quiet: "grey", marks, ways }, seconds: hits.length > 0 ? deepest * pace + 0.5 : 0.7 };
}
