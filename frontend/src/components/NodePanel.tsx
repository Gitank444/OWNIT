import { useEffect } from "react";
import { post, projectUrl, query, useData, type LinkInfo, type NodeDetail } from "../lib/api";
import { useProject } from "../lib/project";
import { link } from "../lib/router";
import { AskMentor } from "./ai";
import { Code, FromCode, Loading, Problem, STATE_HELP, StateLabel } from "./ui";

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
      {unique.length === 0 ? <p className="text-sm text-pencil">{empty}</p> : (
        <ul className="mt-1 space-y-1">
          {unique.map((item) => (
            <li key={`${item.id}|${item.link}`} className="text-sm">
              <span className="text-pencil">{VERBS[item.link]?.[side] ?? item.link} </span>
              <button className="text-left font-mono text-[13px] text-water underline" onClick={() => choose(item.id)}>{item.name}</button>
              {!item.sure && <span className="ml-1.5 border border-dashed border-pencil px-1 text-xs">possible{item.why && `: ${item.why}`}</span>}
              {item.at_line > 0 && <span className="ml-1.5 text-pencil">line {item.at_line}</span>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function NodePanel({ id, choose, close }: { id: string; choose: (id: string) => void; close: () => void }) {
  const { summary } = useProject();
  const { data, error, reload } = useData<NodeDetail>(projectUrl(summary.id, `/node${query({ id })}`));
  useEffect(() => { void post(projectUrl(summary.id, "/seen"), { node: id }).catch(() => undefined); }, [summary.id, id]);
  if (error) return <div className="p-4"><Problem text={error} retry={reload}><button className="btn btn-small" onClick={close}>Close</button></Problem></div>;
  if (!data) return <Loading />;
  const { attrs } = data;
  return (
    <article className="space-y-5 p-4" aria-labelledby="node-name">
      <header>
        <div className="flex items-start justify-between gap-2">
          <p className="text-sm text-pencil">{attrs.async && "Async "}{KINDS[data.kind] ?? data.kind}{data.test && ", in tests"}</p>
          <button className="btn btn-quiet btn-small -mr-2 -mt-1" onClick={close}>Close</button>
        </div>
        <h2 id="node-name" className="font-mono! text-lg! break-all">{data.name}</h2>
        {data.file && <FromCode file={data.file} line={data.line} />}
        {data.doc && <p className="mt-2">{data.doc}</p>}
        {attrs.error && <p className="mt-2 text-flare">{attrs.error}</p>}
        {!data.certain && <p className="mt-2 text-sm">We are not sure about this part, so it is never used in an answer.</p>}
        {data.kind === "package" && attrs.service && <p className="mt-2">Outside service: {attrs.service}</p>}
      </header>
      {data.importance && (
        <section className="border-y border-line py-3">
          <StateLabel state={data.state} />
          <p className="mt-1 text-sm text-pencil">{data.core ? STATE_HELP[data.state] : "This one is not part of your score. The score uses the most important functions."}</p>
          <p className="mt-1 text-sm">{data.importance.entry_points > 0 ? `${data.importance.entry_points} start ${data.importance.entry_points === 1 ? "point reaches" : "points reach"} it.` : "No start point clearly reaches it."} {data.importance.dependents > 0 && `${data.importance.dependents} ${data.importance.dependents === 1 ? "function depends" : "functions depend"} on it.`}</p>
          <div className="mt-3 flex flex-wrap gap-2">
            {data.breakable.length > 0 && <a className="btn btn-main btn-small" href={link(summary.id, "break", { target: data.id })}>Break it</a>}
            {data.questions.length > 0 && <a className="btn btn-small" href={link(summary.id, "practice", { node: data.id })}>Practise this</a>}
          </div>
        </section>
      )}
      {data.kind === "endpoint" && <a className="btn btn-main btn-small" href={link(summary.id, "flow", { entry: data.id })}>Watch this request</a>}
      {data.code && data.code.lines.length > 0 && <Code block={data.code} className="max-h-80" />}
      {(data.kind === "function" || data.kind === "class" || data.kind === "file") && <AskMentor node={data.id} name={data.name} />}
      {attrs.params && attrs.params.length > 0 && (
        <section><h3>Parameters</h3><ul className="mt-1 text-sm">{attrs.params.map((p) => <li key={p.name}><code>{p.name}</code> <span className="text-pencil">{p.required ? "required" : `default ${p.default ?? "set"}`}</span></li>)}</ul></section>
      )}
      <Links title="What uses it" items={data.used_by} side={1} choose={choose} empty="Nothing in this project that we can see." />
      {data.hidden && <p className="border-l-4 border-ochre pl-3 text-sm">There may be more: {data.hidden}.</p>}
      <Links title="What it uses" items={data.uses} side={0} choose={choose} empty="Nothing else in this project." />
      {data.inside.length > 0 && (
        <section><h3>Inside</h3><ul className="mt-1 flex flex-wrap gap-x-3 gap-y-1">{data.inside.map((i) => <li key={i.id}><button className="font-mono text-[13px] text-water underline" onClick={() => choose(i.id)}>{i.name}</button></li>)}</ul></section>
      )}
    </article>
  );
}
