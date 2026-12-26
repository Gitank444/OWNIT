import { useEffect, useState } from "react";
import { post, projectUrl, query, useData, type LinkInfo, type NodeDetail } from "../lib/api";
import { useProject } from "../lib/project";
import { link } from "../lib/router";
import { AskMentor } from "./ai";
import { Code, Dot, FromCode, Loading, Note, Problem, STATE_HELP, STATE_NAMES, StateLabel, StateMark, Title } from "./ui";

const KINDS: Record<string, string> = {
  function: "Function", class: "Class", file: "File", folder: "Folder", endpoint: "Endpoint", package: "Package", config: "Setting",
  graph: "LangGraph graph", graph_node: "Graph step", entry: "Start point",
};
const VERBS: Record<string, [string, string]> = {
  calls: ["calls", "called by"], imports: ["imports", "imported by"], handles: ["runs", "runs for"], depends: ["needs first", "needed by"],
  references: ["mentions", "mentioned in"], reads: ["reads", "read by"], next: ["goes to", "comes from"], inherits: ["builds on", "extended by"],
};

function Links({ title, items, side, choose, empty }: { title: string; items: LinkInfo[]; side: 0 | 1; choose: (id: string) => void; empty: string }) {
  const seen = new Set<string>();
  const unique = items.filter((i) => { const key = `${i.id}|${i.link}`; if (seen.has(key)) return false; seen.add(key); return true; });
  return (
    <section>
      <h3>{title}</h3>
      {unique.length === 0 ? <p className="text-small text-muted">{empty}</p> : (
        <ul className="mt-1 space-y-1">
          {unique.map((item) => (
            <li key={`${item.id}|${item.link}`} className="text-small">
              <span className="text-muted">{VERBS[item.link]?.[side] ?? item.link} </span>
              <button className="text-left font-semibold break-all underline" onClick={() => choose(item.id)}>{item.name}</button>
              {!item.sure && <span className="ml-1.5 rounded-[4px] border border-dashed border-edge px-1 text-tiny">possible{item.why && `: ${item.why}`}</span>}
              {item.at_line > 0 && <span className="ml-1.5 text-muted">line {item.at_line}</span>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

const FEW = 8;

export function NodePanel({ id, choose, close }: { id: string; choose: (id: string) => void; close: () => void }) {
  const { summary, map } = useProject();
  const [all, setAll] = useState(false);
  const { data, error, reload } = useData<NodeDetail>(projectUrl(summary.id, `/node${query({ id })}`));
  useEffect(() => { void post(projectUrl(summary.id, "/seen"), { node: id }).catch(() => undefined); }, [summary.id, id]);
  if (error) return <div className="p-4"><Problem text={error} retry={reload}><button className="btn btn-small" onClick={close}>Close</button></Problem></div>;
  if (!data) return <Loading />;
  const { attrs } = data;
  return (
    <article className="space-y-5 p-4 lg:p-5" aria-labelledby="node-name">
      <header>
        <div className="flex items-start justify-between gap-2">
          <p className="text-small text-muted">{attrs.async && "Async "}{KINDS[data.kind] ?? data.kind}{data.test && ", in tests"}</p>
          <button className="btn btn-quiet btn-small -mr-2 -mt-1" onClick={close}>Close</button>
        </div>
        <Title className="flex items-start gap-2.5"><span id="node-name" className="mb-1.5 flex items-center gap-2.5 text-title break-all">{data.file && <Dot hue={map.hueOf(data.id)} size={18} />}{data.name}</span></Title>
        {data.file && <FromCode file={data.file} line={data.line} />}
        {data.doc && <p className="mt-2">{data.doc}</p>}
        {attrs.error && <p className="mt-2 font-semibold text-fail">{attrs.error}</p>}
        {!data.certain && <p className="mt-2 text-small">We are not sure about this part, so it is never used in an answer.</p>}
        {data.kind === "package" && attrs.service && <p className="mt-2">Outside service: {attrs.service}</p>}
      </header>
      {data.importance && (
        <section className="rounded-box bg-quiet p-3.5">
          <span className="font-semibold"><StateLabel state={data.state} hue={map.hueOf(data.id)} /></span>
          <p className="mt-1 text-small text-muted">{data.core ? STATE_HELP[data.state] : "This one is not part of your score. The score uses the most important functions."}</p>
          <p className="mt-1 text-small">{data.importance.entry_points > 0 ? `${data.importance.entry_points} start ${data.importance.entry_points === 1 ? "point reaches" : "points reach"} it.` : "No start point clearly reaches it."} {data.importance.dependents > 0 && `${data.importance.dependents} ${data.importance.dependents === 1 ? "function depends" : "functions depend"} on it.`}</p>
          <div className="mt-3 flex flex-wrap gap-2">
            {data.breakable.length > 0 && <a className="btn btn-go btn-small" href={link(summary.id, "break", { target: data.id })}>Break it</a>}
            {data.questions.length > 0 && <a className="btn btn-small" href={link(summary.id, "practice", { node: data.id })}>Practise this</a>}
          </div>
        </section>
      )}
      {data.kind === "file" && map.items(data.id).length > 0 && (
        <section data-hue={map.hueOf(data.id)}><h3>Its functions</h3>
          <ul className="mt-2 space-y-1.5">{map.items(data.id).slice(0, all ? undefined : FEW).map((n) => (
            <li key={n.id}><button className="flex w-full items-center gap-2.5 rounded-box border-[1.5px] border-full bg-tint px-3 py-1.5 text-left font-semibold hover:outline-2 hover:outline-ink" aria-label={n.core ? `${n.name}, ${STATE_NAMES[n.state]}` : n.name} onClick={() => choose(n.id)}>
              {n.core && <StateMark state={n.state} size={16} />}<span className="min-w-0 break-all">{n.name}</span></button></li>))}</ul>
          {map.items(data.id).length > FEW && !all && <button className="btn btn-small mt-2" onClick={() => setAll(true)}>Show all {map.items(data.id).length}</button>}</section>
      )}
      {data.kind === "endpoint" && <a className="btn btn-go btn-small" href={link(summary.id, "flow", { entry: data.id })}>Watch this request</a>}
      {data.code && data.code.lines.length > 0 && <Code block={data.code} className="max-h-80" />}
      {(data.kind === "function" || data.kind === "class" || data.kind === "file") && <AskMentor node={data.id} name={data.name} />}
      {attrs.params && attrs.params.length > 0 && (
        <section><h3>Parameters</h3><ul className="mt-1 text-small">{attrs.params.map((p) => <li key={p.name}><code>{p.name}</code> <span className="text-muted">{p.required ? "required" : `default ${p.default ?? "set"}`}</span></li>)}</ul></section>
      )}
      <Links title="What uses it" items={data.used_by} side={1} choose={choose} empty="Nothing in this project that we can see." />
      {data.hidden && <Note>There may be more: {data.hidden}.</Note>}
      <Links title="What it uses" items={data.uses} side={0} choose={choose} empty="Nothing else in this project." />
      {data.inside.length > 0 && data.kind !== "file" && (
        <section><h3>Inside</h3><ul className="mt-1 flex flex-wrap gap-x-3 gap-y-1">{data.inside.map((i) => <li key={i.id}><button className="font-semibold underline" onClick={() => choose(i.id)}>{i.name}</button></li>)}</ul></section>
      )}
    </article>
  );
}
