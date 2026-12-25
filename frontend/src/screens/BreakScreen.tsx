import { useMemo, useState } from "react";
import { Canvas, ToneMark, drawPlaces, type Painted, type Tone } from "../components/Canvas";
import { Chain, Code, FromCode, Loading, Problem, STATE_NAMES, Title } from "../components/ui";
import { messageOf, post, projectUrl, query, useData, type Affected, type Brief, type BreakResult, type BreakTargets, type NodeDetail, type Scenario } from "../lib/api";
import { useProject } from "../lib/project";
import { go, link } from "../lib/router";

const SCENARIOS: Record<Scenario, { name: string; says: string }> = {
  crash: { name: "It raises an error", says: "raises an error every time it runs" },
  delete: { name: "Someone deletes it", says: "is deleted, and nothing else changes" },
  signature: { name: "It gets a new required parameter", says: "gets a new required parameter, and no call is updated" },
};
const NOTHING = "none";

export function BreakScreen({ params }: { params: URLSearchParams }) {
  const { summary } = useProject();
  const { data, error, reload } = useData<BreakTargets>(projectUrl(summary.id, "/break"));
  if (error) return <div className="p-6"><Problem text={error} retry={reload} /></div>;
  if (!data) return <Loading />;
  if (data.targets.length === 0 || data.options.length === 0) {
    return <div className="mx-auto max-w-2xl p-6"><Title>Break it</Title><Problem text="This project has no endpoint or script that we could watch fail."><a className="btn btn-small" href={link(summary.id, "practice")}>Go to practice</a></Problem></div>;
  }
  const target = data.targets.find((t) => t.id === params.get("target"));
  if (!target) return <Choose data={data} />;
  const scenario = target.scenarios.find((s) => s === params.get("how")) ?? target.scenarios[0]!;
  return <Attempt key={`${target.id}|${scenario}`} data={data} target={target} scenario={scenario} />;
}

function Choose({ data }: { data: BreakTargets }) {
  const { summary } = useProject();
  const [text, setText] = useState("");
  const words = text.toLowerCase().trim();
  const found = data.targets.filter((t) => `${t.name} ${t.file}`.toLowerCase().includes(words));
  const shown = found.slice(0, words ? 40 : 12);
  return (
    <div className="mx-auto max-w-4xl p-4 md:p-8">
      <Title sub="Pick a function to break. First you predict the damage. Then OwnIt traces what really depends on it. Your files are never changed.">Break it</Title>
      <label className="block max-w-md font-semibold">Find a function<input className="field mt-1 font-normal" value={text} onChange={(e) => setText(e.target.value)} autoComplete="off" /></label>
      <h2 className="mt-6">{words ? `${found.length} found` : "Good places to start"}</h2>
      {shown.length === 0 ? <p className="mt-2">No function has this name. <button className="btn btn-small" onClick={() => setText("")}>Show all</button></p> : (
        <ul className="mt-2 grid border-t border-line md:grid-cols-2 md:gap-x-8">
          {shown.map((t) => <li key={t.id} className="border-b border-line"><a className="block py-2.5 text-ink no-underline hover:bg-water-soft md:px-2" href={link(summary.id, "break", { target: t.id })}><span className="block font-mono text-[15px] font-semibold">{t.name}</span><span className="text-sm text-pencil">{t.file}:{t.line}</span></a></li>)}
        </ul>
      )}
      {found.length > shown.length && <p className="mt-3 text-sm text-pencil">{found.length - shown.length} more. Search to find them.</p>}
    </div>
  );
}

function Attempt({ data, target, scenario }: { data: BreakTargets; target: BreakTargets["targets"][number]; scenario: Scenario }) {
  const { summary, reload } = useProject();
  const detail = useData<NodeDetail>(projectUrl(summary.id, `/node${query({ id: target.id })}`));
  const [picked, setPicked] = useState<string[]>([]);
  const [result, setResult] = useState<BreakResult | null>(null);
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  const toggle = (id: string) => setPicked((now) => (id === NOTHING ? (now.includes(id) ? [] : [id]) : now.includes(id) ? now.filter((p) => p !== id) : [...now.filter((p) => p !== NOTHING), id]));
  const submit = () => {
    setSending(true);
    setError("");
    post<BreakResult>(projectUrl(summary.id, "/break"), { target: target.id, scenario, prediction: picked })
      .then((r) => { setResult(r); reload(); }, (e: unknown) => setError(messageOf(e))).finally(() => setSending(false));
  };
  if (result) return <Outcome data={data} result={result} picked={picked} again={() => { setResult(null); setPicked([]); }} />;
  const endpoints = data.options.every((o) => o.kind === "endpoint");
  return (
    <div className="mx-auto grid max-w-6xl gap-6 p-4 md:p-6 lg:grid-cols-2">
      <div className="min-w-0 space-y-4">
        <Title sub={<FromCode file={target.file} line={target.line} />}>Break <span className="font-mono text-[0.85em]">{target.name}</span></Title>
        <fieldset>
          <legend className="font-head text-lg font-semibold">What happens to it?</legend>
          <div className="mt-2 space-y-2">
            {target.scenarios.map((s) => <label key={s} className="pick cursor-pointer"><input type="radio" name="how" checked={s === scenario} onChange={() => go(link(summary.id, "break", { target: target.id, how: s }))} /><span>{SCENARIOS[s].name}</span></label>)}
          </div>
        </fieldset>
        {detail.data?.code ? <Code block={detail.data.code} className="max-h-[22rem]" /> : detail.error ? <Problem text={detail.error} retry={detail.reload} /> : <Loading />}
        <a href={link(summary.id, "break")} className="inline-block">Choose another function</a>
      </div>
      <form className="min-w-0" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <fieldset disabled={sending}>
          <legend className="font-head text-2xl font-bold">Your prediction</legend>
          <p className="mb-3 mt-1"><code>{target.name}</code> {SCENARIOS[scenario].says}. Which {endpoints ? "endpoints" : "start points"} can fail? Choose all that apply.</p>
          <div className="grid max-h-[26rem] gap-2 overflow-y-auto p-1">
            {data.options.map((o) => <label key={o.id} className="pick cursor-pointer"><input type="checkbox" checked={picked.includes(o.id)} onChange={() => toggle(o.id)} /><span className="font-mono text-[14px]">{o.name}</span></label>)}
            <label className="pick cursor-pointer"><input type="checkbox" checked={picked.includes(NOTHING)} onChange={() => toggle(NOTHING)} /><span>Nothing here fails</span></label>
          </div>
        </fieldset>
        {error && <div className="mt-3"><Problem text={error} /></div>}
        <button className="btn btn-main mt-4 text-lg" disabled={picked.length === 0 || sending}>{sending ? "Breaking…" : "Break it"}</button>
        {picked.length === 0 && <p className="mt-2 text-sm text-pencil">Predict first. That is how it sticks.</p>}
      </form>
    </div>
  );
}

const PACE = 0.55; // seconds per link

function Outcome({ data, result, picked, again }: { data: BreakTargets; result: BreakResult; picked: string[]; again: () => void }) {
  const { summary } = useProject();
  const { impact } = result;
  const affected = useMemo(() => new Map(impact.affected.map((a) => [a.id, a])), [impact]);
  const failing = data.options.filter((o) => affected.has(o.id));
  const [focus, setFocus] = useState<string | null>(failing[0]?.id ?? null);
  const [run, setRun] = useState(0);
  const { drawing, painted } = useMemo(() => spread(data, result, affected), [data, result, affected]);
  const nothing = failing.length === 0;
  const saidRight = data.options.filter((o) => picked.includes(o.id) === affected.has(o.id)).length;
  const headline = result.correct ? (nothing ? "Right. Nothing here fails." : "Exactly right.") : `You got ${saidRight} of ${data.options.length} right.`;
  const later = impact.affected.filter((a) => a.kind === "file" && !a.test);
  const tests = impact.affected.filter((a) => a.test && a.kind === "function");
  const shown = focus ? affected.get(focus) : undefined;
  return (
    <div className="grid h-full gap-4 *:min-w-0 p-4 lg:grid-cols-[minmax(0,1fr)_minmax(22rem,28rem)]">
      <div className="flex min-h-0 min-w-0 flex-col">
        <Canvas key={run} drawing={drawing} painted={painted} chosen={focus} choose={(id) => { if (affected.has(id)) setFocus(id); }} className="hidden min-h-96 flex-1 border border-line md:block"
          label="How the break spreads. The same result is listed beside the map." />
        <div className="sheet flex flex-wrap items-center gap-x-4 gap-y-1 px-3 py-2 text-sm md:border-t-0">
          <span><ToneMark tone="will" /> fails every time</span><span><ToneMark tone="may" /> can fail</span><span><ToneMark tone="safe" /> keeps working</span>
          <button className="btn btn-quiet btn-small ml-auto hidden md:inline-flex" onClick={() => setRun(run + 1)}>Play again</button>
        </div>
      </div>
      <div className="min-h-0 space-y-5 lg:overflow-y-auto lg:pr-1">
        <Title sub={<><code>{impact.target.name}</code> {SCENARIOS[impact.scenario].says}.</>}>{headline}</Title>
        <Credit result={result} />
        <section>
          <h2>Your prediction and the code</h2>
          <table className="mt-2 w-full text-left text-[15px]">
            <thead className="text-sm text-pencil"><tr><th className="pb-1 font-semibold">Start point</th><th className="pb-1 font-semibold">You said</th><th className="pb-1 font-semibold">In the code</th></tr></thead>
            <tbody>
              {data.options.map((o) => {
                const hit = affected.get(o.id);
                const said = picked.includes(o.id);
                const same = said === Boolean(hit);
                return (
                  <tr key={o.id} className={`border-t border-line align-top ${same ? "" : "bg-ochre-soft"}`}>
                    <th scope="row" className="py-1.5 pl-1 font-normal">{hit ? <button className="text-left font-mono text-[13px] text-water underline aria-pressed:font-semibold" aria-pressed={focus === o.id} onClick={() => setFocus(o.id)}>{o.name}</button> : <span className="font-mono text-[13px]">{o.name}</span>}</th>
                    <td className="py-1.5">{said ? "fails" : "works"}</td>
                    <td className="py-1.5 font-semibold">{hit ? <span className="text-flare">{hit.level === "will" ? "✕ fails" : "? can fail"}</span> : <span className="text-land">✓ works</span>}{!same && <span className="block text-sm font-normal text-ink">{hit ? "you missed this" : "not connected"}</span>}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </section>
        {impact.open.length > 0 && <div className="border-l-4 border-ochre pl-3 text-sm"><p className="font-semibold">This list may be incomplete.</p>{impact.open.map((o) => <p key={o}>{o}</p>)}</div>}
        {shown && <section><div className="mb-2 flex flex-wrap items-center justify-between gap-2"><h2>Why {shown.name} {shown.level === "will" ? "fails" : "can fail"}</h2><FromCode /></div><Chain steps={shown.chain} />{shown.why_may && <p className="mt-2 border-l-4 border-ochre pl-3 text-sm">Not every time: {shown.why_may}.</p>}{shown.when === "startup" && <p className="mt-2 text-sm">This happens when the app starts, before any request.</p>}</section>}
        {nothing && <section><h2>Why nothing here fails</h2><p className="mt-1">No start point in this list reaches <code>{impact.target.name}</code> as far as the code shows.</p></section>}
        {(later.length > 0 || tests.length > 0) && <p className="text-sm">{later.length > 0 && <>Files that no longer load: {later.map((f) => <code key={f.id} className="mr-2">{f.id}</code>)}</>}{tests.length > 0 && <>{tests.length} {tests.length === 1 ? "test" : "tests"} would notice this.</>}</p>}
        <div className="flex flex-wrap gap-2 border-t border-line pt-4">
          <a className="btn btn-main" href={link(summary.id, "break")}>Break another</a>
          {!result.correct && <button className="btn" onClick={again}>Try this one again</button>}
          <a className="btn" href={link(summary.id, "practice")}>Go to practice</a>
        </div>
      </div>
    </div>
  );
}

/** What this answer did to the map, in plain words. */
export function Credit({ result }: { result: { correct: boolean; repeat: boolean; changes: BreakResult["changes"]; counts?: boolean } }) {
  if (result.counts === false) return <p className="border-l-4 border-ochre pl-3 text-sm">This one does not change your ownership. {"Some links are uncertain, or the answer is in the question itself, so it would not be fair proof."}</p>;
  if (result.repeat) return <p className="border-l-4 border-ochre pl-3">Right, but you saw this answer a moment ago, so it is not proof yet. Answer three other questions, then try it again.</p>;
  return (
    <>
      {result.changes.map((c) => (
        <p key={c.id} className={`border-l-4 pl-3 ${c.before !== c.after && result.correct ? "border-land" : "border-line"}`}>
          <code>{c.name}</code> {c.before === c.after ? <>stays <strong>{STATE_NAMES[c.after].toLowerCase()}</strong>.</> : <>moved from {STATE_NAMES[c.before].toLowerCase()} to <strong>{STATE_NAMES[c.after].toLowerCase()}</strong>.</>}
          {result.correct && c.after === "practised" && " One more correct answer of another kind and you own it."}
        </p>
      ))}
    </>
  );
}

function spread(data: BreakTargets, { impact }: BreakResult, affected: Map<string, Affected>) {
  const hits = data.options.flatMap((o) => affected.get(o.id) ?? []).slice(0, 14);
  const safe = data.options.filter((o) => !affected.has(o.id)).slice(0, 8);
  const places: Brief[] = [impact.target];
  const links: { from: string; to: string; certain: boolean }[] = [];
  const tones = new Map<string, Tone>([[impact.target.id, "target"]]);
  const roads: NonNullable<Painted["roads"]> = new Map();
  for (const hit of hits) {
    let from = impact.target.id;
    hit.chain.forEach((step, i) => {
      const to = step.id;
      if (!to || to === from) return;
      const node = to === hit.id ? hit : affected.get(to);
      if (!node) return;
      places.push(node);
      links.push({ from, to, certain: node.level === "will" });
      tones.set(to, node.level);
      const id = `${from}>${to}`;
      if (!roads.has(id)) roads.set(id, { look: "break", delay: 0.3 + i * PACE });
      from = to;
    });
  }
  for (const option of safe) { places.push(option); tones.set(option.id, "safe"); }
  return { drawing: drawPlaces(places, links), painted: { tones, roads } satisfies Painted };
}
