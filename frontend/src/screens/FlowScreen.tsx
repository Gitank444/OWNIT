import { useEffect, useMemo, useState } from "react";
import { Canvas, drawPlaces, type Painted, type Tone } from "../components/Canvas";
import { Code, FromCode, Loading, Problem, Title } from "../components/ui";
import { post, projectUrl, query, useData, type CodeBlock, type Flow, type FlowStep } from "../lib/api";
import { useProject } from "../lib/project";
import { go, link } from "../lib/router";

const SPEEDS = [{ name: "Slow", ms: 3600 }, { name: "Normal", ms: 2000 }, { name: "Fast", ms: 900 }];

export function FlowScreen({ params }: { params: URLSearchParams }) {
  const { summary } = useProject();
  const entries = summary.entries;
  const wanted = params.get("entry");
  const entry = entries.find((e) => e.id === wanted)?.id ?? entries[0]?.id ?? null;
  const { data, error, reload } = useData<Flow>(entry ? projectUrl(summary.id, `/flow${query({ entry })}`) : null);
  if (!entry) {
    return <div className="mx-auto max-w-2xl p-6"><Title>Watch a request</Title><Problem text="OwnIt found no endpoint and no script to start from in this project."><a className="btn btn-small" href={link(summary.id, "break")}>Break a function instead</a></Problem></div>;
  }
  return (
    <div className="flex h-full flex-col p-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <Title sub="Each step is one function starting. The marked line is the line that led there.">Watch a request</Title>
        <label className="mb-4 flex items-center gap-2 font-semibold">Start at
          <select className="field w-auto! max-w-72 font-mono text-sm" value={entry} onChange={(e) => go(link(summary.id, "flow", { entry: e.target.value }))}>
            {entries.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
          </select>
        </label>
      </div>
      {error ? <Problem text={error} retry={reload} /> : !data ? <Loading text="Following the code" /> : <Player key={entry} flow={data} />}
    </div>
  );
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

function Player({ flow }: { flow: Flow }) {
  const { summary } = useProject();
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

  const drawing = useMemo(() => drawPlaces(
    steps.map((s) => ({ id: s.node, name: s.name, file: s.file, kind: s.kind })),
    steps.filter((s) => s.parent >= 0).map((s) => ({ from: steps[s.parent]!.node, to: s.node, certain: s.certain })),
  ), [steps]);
  const painted = useMemo<Painted>(() => {
    const tones = new Map<string, Tone>(steps.slice(0, at).map((s) => [s.node, "past"]));
    tones.set(step.node, "now");
    const roads: Painted["roads"] = new Map();
    for (const s of steps.slice(0, at + 1)) if (s.parent >= 0) roads.set(`${steps[s.parent]!.node}>${s.node}`, { look: "strong" });
    if (step.parent >= 0) roads.set(`${steps[step.parent]!.node}>${step.node}`, { look: "walk" });
    return { tones, roads, dimOthers: true };
  }, [steps, at, step]);
  const move = (to: number) => { setPlaying(false); setAt(Math.max(0, Math.min(steps.length - 1, to))); };

  const caller = step.parent >= 0 ? steps[step.parent]! : null;
  const services = step.services.map((s) => ({ ...s, does: Object.entries(SERVICES).find(([k]) => s.service.toLowerCase().includes(k))?.[1] ?? `uses ${s.service}` }));
  return (
    <div className="grid min-h-0 flex-1 gap-4 *:min-w-0 lg:grid-cols-[minmax(0,1fr)_minmax(21rem,27rem)]" onKeyDown={(e) => {
      if ((e.target as HTMLElement).closest("select, input")) return;
      if (e.key === "ArrowRight") move(at + 1);
      if (e.key === "ArrowLeft") move(at - 1);
    }}>
      <div className="flex min-h-0 min-w-0 flex-col">
        <Canvas drawing={drawing} label="The path of this request. The steps are also listed in the step list." painted={painted} follow={step.node} className="hidden min-h-72 flex-1 border border-line md:block"
          choose={(id) => { const found = steps.findIndex((s) => s.node === id); if (found >= 0) move(found); }} />
        <div className="sheet flex flex-wrap items-center gap-2 p-2 md:border-t-0">
          <button className="btn btn-main btn-small w-20" onClick={() => { if (last && !playing) setAt(0); setPlaying(!playing); }}>{playing ? "Pause" : last ? "Replay" : "Play"}</button>
          <button className="btn btn-small" onClick={() => move(at - 1)} disabled={at === 0}>Back</button>
          <button className="btn btn-small" onClick={() => move(at + 1)} disabled={last}>Next</button>
          <input type="range" className="min-w-28 flex-1 accent-(--water)" min={0} max={steps.length - 1} value={at} aria-label="Step" aria-valuetext={`Step ${at + 1} of ${steps.length}: ${step.name}`} onChange={(e) => move(Number(e.target.value))} />
          <span className="font-mono text-sm">{at + 1} / {steps.length}</span>
          <label className="text-sm">Speed <select className="border border-pencil bg-sheet px-1 py-1" value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>{SPEEDS.map((s, i) => <option key={s.name} value={i}>{s.name}</option>)}</select></label>
        </div>
      </div>
      <div className="min-h-0 space-y-4 lg:overflow-y-auto">
        <section aria-live={playing ? "off" : "polite"}>
          <h2>{say(step)}</h2>
          {step.branch && <p className="mt-1 border-l-4 border-ochre pl-3 text-sm">May be skipped: {step.branch}.</p>}
          {!step.certain && !step.branch && <p className="mt-1 border-l-4 border-ochre pl-3 text-sm">Possible step. We cannot be sure from the code alone.</p>}
          {services.length > 0 && <p className="mt-1 text-sm">Here your code {services.map((s) => `${s.does} (${s.name})`).join(" and ")}.</p>}
        </section>
        {caller && step.call_file && <Snippet title="Called from" file={step.call_file} start={step.call_line - 3} end={step.call_line + 3} hot={[step.call_line]} />}
        {step.file && step.kind !== "graph_node" && step.kind !== "endpoint" && !step.repeat && <Snippet title={`Code of ${step.name}`} file={step.file} start={step.line} end={Math.min(step.end_line, step.line + 60)} hot={[]} />}
        {last && (
          <section className="border-t border-ink pt-3">
            <h3>That is the whole path.</h3>
            <p className="text-sm">Now see if you can say what happens when one part fails.</p>
            <a className="btn btn-main btn-small mt-2" href={link(summary.id, "break")}>Break something</a>
          </section>
        )}
        <details>
          <summary className="cursor-pointer font-semibold">All {steps.length} steps</summary>
          <ol className="mt-2 space-y-0.5">
            {steps.map((s) => (
              <li key={s.index} style={{ paddingLeft: `${Math.min(s.depth, 7) * 0.8}rem` }}>
                <button className="text-left font-mono text-[13px] hover:text-water aria-[current=step]:font-semibold aria-[current=step]:text-water" aria-current={s.index === at ? "step" : undefined} onClick={() => move(s.index)}>{s.index + 1}. {s.name}{s.branch && " (maybe)"}{s.repeat && " (again)"}</button>
              </li>
            ))}
          </ol>
        </details>
        {(flow.unclear.length > 0 || flow.cut) && (
          <details>
            <summary className="cursor-pointer font-semibold">What we could not follow</summary>
            {flow.cut && <p className="text-sm">The path is longer than this. We stopped at {steps.length} steps.</p>}
            <ul className="mt-1 list-disc pl-5 text-sm">{flow.unclear.map((u, i) => <li key={i}><code>{u.text}</code> in {u.file}:{u.line}. {u.reason}</li>)}</ul>
          </details>
        )}
      </div>
    </div>
  );
}

function Snippet({ title, file, start, end, hot }: { title: string; file: string; start: number; end: number; hot: number[] }) {
  const { summary } = useProject();
  const { data, error, reload } = useData<CodeBlock>(projectUrl(summary.id, `/code${query({ file, start: String(Math.max(1, start)), end: String(end) })}`));
  return (
    <section>
      <div className="mb-1 flex flex-wrap items-center justify-between gap-2"><h3>{title}</h3><FromCode file={file} line={hot[0] ?? start} /></div>
      {error ? <Problem text={error} retry={reload} /> : data ? <Code block={data} hot={hot} className="max-h-64" /> : <Loading />}
    </section>
  );
}
