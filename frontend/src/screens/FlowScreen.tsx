import { useCallback, useEffect, useMemo, useState } from "react";
import { Atlas, type Mark, type Paint, type Way } from "../components/Atlas";
import { Icon, serviceIcon } from "../components/Icon";
import { Trail, type Stop } from "../components/Trail";
import { Code, Dot, Empty, FromCode, Loading, Note, Problem, Title } from "../components/ui";
import { post, projectUrl, query, useData, type CodeBlock, type Flow, type FlowStep } from "../lib/api";
import { chapters } from "../lib/chapters";
import type { MapView } from "../lib/mapModel";
import { useProject } from "../lib/project";
import { useWide } from "../lib/wide";
import { go, link } from "../lib/router";
import { MapAndPanel } from "./BreakScreen";

const SPEEDS = [{ name: "Slow", ms: 3600 }, { name: "Normal", ms: 2000 }, { name: "Fast", ms: 900 }];

export function FlowScreen({ params }: { params: URLSearchParams }) {
  const { summary } = useProject();
  const { entries, watch } = summary;
  const wanted = params.get("entry");
  const entry = entries.find((e) => e.id === wanted)?.id ?? watch ?? entries[0]?.id ?? null;
  const { data, error, reload } = useData<Flow>(entry ? projectUrl(summary.id, `/flow${query({ entry })}`) : null);
  if (!entry) return <Empty icon="watch" title="No request to watch"><p>OwnIt found no endpoint and no script to start from in this project.</p><a className="btn btn-go" href={link(summary.id, "break")}>Break a function instead</a></Empty>;
  if (error) return <div className="p-6"><Problem text={error} retry={reload} /></div>;
  if (!data) return <Loading text="Following the code" />;
  return <Player key={entry} flow={data} entry={entry} />;
}

const SERVICES: Record<string, string> = { llm: "asks a language model", model: "asks a language model", database: "uses the database", vector: "searches vectors", http: "calls another server" };

function say(step: FlowStep): string {
  if (step.index === 0) return `${step.name} starts here.`;
  const name = `“${step.name}”`;
  if (step.repeat === "back") return `The graph can go back to ${name}.`;
  if (step.repeat === "recursion") return `It calls ${name} again, from inside itself.`;
  if (step.repeat === "again") return `${name} runs again. You already saw its steps.`;
  if (step.kind === "graph_node") return `The graph reaches the step ${name}.`;
  if (step.kind === "graph") return `The graph ${name} starts.`;
  return { "handled by": `${name} handles the request.`, "chooses the next step": `${name} chooses the next step.` }[step.text]
    ?? (step.text.startsWith("FastAPI") ? `FastAPI runs ${name} first, because the endpoint depends on it.` : `${name} starts.`);
}

function Player({ flow, entry }: { flow: Flow; entry: string }) {
  const { summary, map } = useProject();
  const wide = useWide();
  const { steps } = flow;
  const [at, setAt] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const step = steps[at]!;
  const last = at >= steps.length - 1;
  useEffect(() => { void post(projectUrl(summary.id, "/seen"), { node: step.node }).catch(() => undefined); }, [summary.id, step.node]);
  useEffect(() => {
    if (!playing) return;
    const timer = window.setTimeout(() => (last ? setPlaying(false) : setAt(at + 1)), SPEEDS[speed]!.ms);
    return () => window.clearTimeout(timer);
  }, [playing, at, last, speed]);
  const move = useCallback((to: number) => { setPlaying(false); setAt(Math.max(0, Math.min(steps.length - 1, to))); }, [steps]);

  const parts = useMemo(() => chapters(steps), [steps]);
  const part = parts.findIndex((p) => at >= p.from && at <= p.to);
  const view = useMemo<MapView>(() => ({ opened: [], tests: false, services: true, keep: [...new Set(steps.flatMap((s) => map.land(s.file)?.folder ?? []))] }), [steps, map]);
  // From the start to the current step, without the side ways that are already over.
  const line = useMemo(() => { const found: FlowStep[] = []; for (let i = at; i >= 0; i = steps[i]!.parent) found.unshift(steps[i]!); return found; }, [steps, at]);
  const services = useMemo(() => step.services.map((s) => ({ ...s, id: map.data.nodes.find((n) => n.kind === "package" && n.name === s.name)?.id, does: Object.entries(SERVICES).find(([k]) => s.service.toLowerCase().includes(k))?.[1] ?? `uses ${s.service}` })), [step, map]);
  const paint = useMemo<Paint>(() => {
    const marks = new Map<string, Mark>(), ways: Way[] = [];
    line.forEach((s, i) => {
      const now = i === line.length - 1;
      marks.set(s.node, { tone: now ? "now" : "trail", text: s.name, words: now ? `${s.name} is running now` : `on the way: ${s.name}`, door: i === 0 });
      if (i > 0) ways.push({ from: line[i - 1]!.node, to: s.node, look: now ? "walk" : "trail" });
    });
    for (const s of services) if (s.id) { marks.set(s.id, { tone: "now", text: s.name, words: "the request leaves your project here" }); ways.push({ from: step.node, to: s.id, look: "trail" }); }
    return { quiet: "pale", marks, ways };
  }, [line, services, step]);
  const stops = useMemo<Stop[]>(() => line.map((s, i) => ({ name: s.name, place: s.file ? `${s.file}:${s.line}` : "", hue: map.hueOf(s.file || s.node), tone: i === line.length - 1 ? "now" : "past", icon: i === 0 ? "flag" : undefined })), [line, map]);
  const choose = useCallback((id: string) => {
    const found = steps.findIndex((s) => s.file === id || (id.startsWith("folder:") && s.file.startsWith(id.slice(7))));
    if (found >= 0) move(found);
  }, [steps, move]);

  const caller = step.parent >= 0 ? steps[step.parent]! : null;
  const controls = (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-2 px-4 pt-1 pb-3 max-md:border-b max-md:border-rule max-md:bg-card max-md:py-3">
      <button className={`btn btn-small w-24 ${last ? "" : "btn-go"}`} onClick={() => { if (last && !playing) setAt(0); setPlaying(!playing); }}><Icon name={playing ? "pause" : "play"} size={16} weight={2.4} />{playing ? "Pause" : last ? "Replay" : "Play"}</button>
      <button className="btn btn-small" onClick={() => move(at - 1)} disabled={at === 0}><Icon name="back" size={16} />Back</button>
      <button className="btn btn-small" onClick={() => move(at + 1)} disabled={last}>Next<Icon name="next" size={16} /></button>
      <div className="flex min-w-40 flex-1 flex-col gap-1">
        <div aria-hidden className="flex h-2.5 gap-[3px]">
          {parts.map((p, i) => <span key={p.from} className="overflow-hidden rounded-[3px] bg-card outline outline-edge" style={{ flex: `${p.to - p.from + 1} 1 0` }}><span className="block h-full bg-ink" style={{ width: i < part ? "100%" : i > part ? 0 : `${(100 * (at - p.from + 1)) / (p.to - p.from + 1)}%` }} /></span>)}
        </div>
        <input type="range" className="h-4 w-full accent-(--ink)" min={0} max={steps.length - 1} value={at} aria-label="Step" aria-valuetext={`Step ${at + 1} of ${steps.length}: ${step.name}`} onChange={(e) => move(Number(e.target.value))} />
      </div>
      <span className="text-small font-semibold tabular-nums">{at + 1} / {steps.length}</span>
      <label className="text-small">Speed <select className="rounded-[6px] border border-edge bg-card px-1.5 py-1" value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>{SPEEDS.map((s, i) => <option key={s.name} value={i}>{s.name}</option>)}</select></label>
    </div>
  );
  const start = (
    <label className="flex min-w-0 items-center gap-2 text-small font-semibold">Start at
      <select className="field min-h-[2.15rem]! w-auto! max-w-72 min-w-0 py-1! text-small" value={entry} onChange={(e) => go(link(summary.id, "flow", { entry: e.target.value }))}>
        {summary.entries.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
      </select>
    </label>
  );
  return (
    <div className="lg:h-full" onKeyDown={(e) => {
      if ((e.target as HTMLElement).closest("select, input, textarea")) return;
      if (e.key === "ArrowRight") move(at + 1);
      if (e.key === "ArrowLeft") move(at - 1);
    }}>
      <MapAndPanel
        map={<Atlas map={map} view={view} paint={paint} follow={step.node} choose={choose} label="The way of this request over your project. The steps are also listed beside the map." className="flex-1" tools={start} legend={controls} />}
        panel={
          <>
            {!wide && <div className="sticky top-0 z-10">{controls}</div>}
            <div className="space-y-5 p-4 lg:p-5">
              <div><Title><span className="block font-sans text-small font-semibold tracking-normal text-muted">Watch a request</span><span className="mt-0.5 block text-title break-words">{steps[0]!.name}</span></Title>
                {!wide && <div className="mt-3">{start}</div>}</div>
              {!wide && <Trail stops={stops} label="The way to the current step" />}
              <section aria-live={playing ? "off" : "polite"} className="rounded-panel border-2 border-full bg-tint p-4" data-hue={map.hueOf(step.file || step.node)}>
                <h2 className="break-words">{say(step)}</h2>
                {step.file && <p className="mt-1 text-small break-words">{map.land(step.file)?.name}, {step.file.split("/").at(-1)}</p>}
                {step.branch && <p className="mt-2 text-small"><strong>May be skipped:</strong> {step.branch}.</p>}
                {!step.certain && !step.branch && <p className="mt-2 text-small"><strong>Possible step.</strong> We cannot be sure from the code alone.</p>}
              </section>
              {services.map((s) => <p key={s.name} className="flex items-start gap-3 rounded-panel border-2 border-dashed border-ink p-3.5"><Icon name={serviceIcon(s.service)} size={24} /><span><strong className="block">The request leaves your project here</strong><span className="text-small">Your code {s.does} ({s.name}, line {s.line}).</span></span></p>)}
              {caller && step.call_file && <Snippet title="Called from" file={step.call_file} start={step.call_line - 3} end={step.call_line + 3} hot={[step.call_line]} />}
              {step.file && step.kind !== "graph_node" && step.kind !== "endpoint" && !step.repeat && <Snippet title={`Code of ${step.name}`} file={step.file} start={step.line} end={Math.min(step.end_line, step.line + 60)} hot={[]} />}
              {last && (
                <section className="next">
                  <h2>That is the whole path.</h2>
                  <p className="mt-1">Now see if you can say what happens when one part fails.</p>
                  <a className="btn" href={link(summary.id, "break")}>Break something</a>
                </section>
              )}
              <Parts steps={steps} parts={parts} part={part} at={at} move={move} />
              {(flow.unclear.length > 0 || flow.cut) && (
                <details className="text-small">
                  <summary className="font-semibold">What we could not follow</summary>
                  {flow.cut && <Note>The path is longer than this. We stopped at {steps.length} steps.</Note>}
                  <ul className="mt-1.5 list-disc pl-5">{flow.unclear.map((u, i) => <li key={i} className="break-words"><code>{u.text}</code> in {u.file}:{u.line}. {u.reason}</li>)}</ul>
                </details>
              )}
            </div>
          </>
        } />
    </div>
  );
}

/** A long request as a few parts. The current one is open; the others can be skipped or opened. */
function Parts({ steps, parts, part, at, move }: { steps: FlowStep[]; parts: ReturnType<typeof chapters>; part: number; at: number; move: (to: number) => void }) {
  const { map } = useProject();
  const next = parts[part + 1];
  return (
    <section>
      <div className="flex items-center justify-between gap-2"><h2>{parts.length > 1 ? `${parts.length} parts, ${steps.length} steps` : `All ${steps.length} ${steps.length === 1 ? "step" : "steps"}`}</h2>
        {next && <button className="btn btn-small" onClick={() => move(next.from)}><Icon name="skip" size={15} />Skip this part</button>}</div>
      <ol className="mt-2.5 space-y-1.5">
        {parts.map((p, i) => (
          <li key={p.from} data-hue={map.hueOf(p.file || steps[p.from]!.node)} className={`rounded-box border-[1.5px] ${i === part ? "border-ink" : "border-quiet-line"}`}>
            <button className="flex w-full items-center gap-2.5 px-3 py-2 text-left" aria-expanded={i === part} onClick={() => move(p.from)}>
              <Dot hue={map.hueOf(p.file || steps[p.from]!.node)} /><span className="min-w-0 flex-1 font-semibold break-words">{p.title}</span><span className="text-tiny whitespace-nowrap text-muted">{p.to - p.from + 1} {p.to === p.from ? "step" : "steps"}</span></button>
            {i === part && p.to > p.from && (
              <ol className="border-t border-rule px-3 py-2 text-small">
                {steps.slice(p.from, p.to + 1).map((s) => (
                  <li key={s.index} style={{ paddingLeft: `${Math.min(s.depth - steps[p.from]!.depth, 7) * 0.7}rem` }}>
                    <button className="rounded-[5px] px-1.5 py-0.5 text-left break-all hover:underline aria-[current=step]:bg-ink aria-[current=step]:font-semibold aria-[current=step]:text-card" aria-current={s.index === at ? "step" : undefined} onClick={() => move(s.index)}>{s.index + 1}. {s.name}{s.branch && " (maybe)"}{s.repeat && " (again)"}</button>
                  </li>
                ))}
              </ol>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}

function Snippet({ title, file, start, end, hot }: { title: string; file: string; start: number; end: number; hot: number[] }) {
  const { summary } = useProject();
  const { data, error, reload } = useData<CodeBlock>(projectUrl(summary.id, `/code${query({ file, start: String(Math.max(1, start)), end: String(end) })}`));
  return (
    <section>
      <div className="mb-1.5 flex flex-wrap items-center justify-between gap-x-2 gap-y-1"><h3 className="break-words">{title}</h3><FromCode file={file} line={hot[0] ?? start} /></div>
      {error ? <Problem text={error} retry={reload} /> : data ? <Code block={data} hot={hot} className="max-h-72" /> : <Loading />}
    </section>
  );
}
