import { useState } from "react";
import { Diagram } from "../components/Diagram";
import { Code, Dot, Empty, FromCode, Loading, Problem, Title } from "../components/ui";
import { projectUrl, useData, type CodeBlock } from "../lib/api";
import { useProject } from "../lib/project";
import { link } from "../lib/router";
import { Rich } from "../components/Rich";

interface ConceptRow { id: string; title: string; short: string; places: number; files: string[]; needs: string[] }
interface Concept {
  id: string; title: string; short: string; basic: string; example: string; tradeoffs: string[]; when_not: string[]; deeper: string;
  interview: { question: string; strong: string[]; weak: string }[]; sources: { title: string; url: string }[];
  places: { text: string; file: string; line: number; node: string; code: CodeBlock }[];
}

export function LearnScreen({ params }: { params: URLSearchParams }) {
  const { summary, map } = useProject();
  const { data, error, reload } = useData<ConceptRow[]>(projectUrl(summary.id, "/learn"));
  if (error) return <div className="p-6"><Problem text={error} retry={reload} /></div>;
  if (!data) return <Loading />;
  if (data.length === 0) return <Empty icon="learn" title="No lesson for this project yet"><p>OwnIt has no lesson for the techniques in this code.</p><a className="btn btn-go" href={link(summary.id, "practice")}>Go to practice</a></Empty>;
  const chosen = data.find((c) => c.id === params.get("concept")) ?? data[0]!;
  // On a phone the path runs sideways: bring the current stop into view.
  const show = (stop: HTMLLIElement | null) => { const path = stop?.parentElement; if (path && path.scrollWidth > path.clientWidth) path.scrollLeft = stop!.offsetLeft - path.offsetLeft - 60; };
  // Each stop has the colour of the island where the idea is used most.
  const home = (row: ConceptRow) => map.lands.map((l) => ({ l, n: row.files.filter((f) => map.folderOf(f) === l.folder).length })).filter((x) => x.n > 0).sort((a, b) => b.n - a.n)[0]?.l;
  return (
    <div className="grid *:min-w-0 lg:min-h-full lg:grid-cols-[19rem_minmax(0,1fr)]">
      <nav aria-label="Concepts" className="border-rule bg-sea p-4 max-lg:border-b lg:border-r lg:p-5">
        <h2>Your path</h2>
        <p className="mb-4 text-small">Ideas in this project, each one builds on those before.</p>
        <ol className="max-lg:flex max-lg:gap-2 max-lg:overflow-x-auto max-lg:pb-2">
          {data.map((c, i) => {
            const land = home(c), now = c === chosen;
            return (
              <li key={c.id} ref={now ? show : undefined} className="relative max-lg:flex-none lg:pb-2" data-hue={land?.hue ?? "none"}>
                {i < data.length - 1 && <span aria-hidden className="absolute top-8 -bottom-2 left-[1.45rem] w-[3px] bg-ink max-lg:hidden" />}
                <a href={link(summary.id, "learn", { concept: c.id })} aria-current={now ? "page" : undefined}
                  className="relative flex items-center gap-3 rounded-box px-2.5 py-1.5 no-underline hover:bg-shallow aria-[current=page]:bg-card">
                  <span className={`grid h-7 w-7 flex-none place-items-center rounded-full border-2 text-tiny font-bold ${land ? "border-full bg-full text-on" : "border-dashed border-edge bg-card"}`}>{i + 1}</span>
                  <span className="min-w-0"><span className="block font-semibold max-lg:whitespace-nowrap">{c.title}</span><span className="block truncate text-tiny">{land ? land.name : "Good to know first"}</span></span>
                </a>
              </li>
            );
          })}
        </ol>
      </nav>
      <div className="mx-auto w-full max-w-3xl min-w-0 p-4 lg:p-8"><Lesson key={chosen.id} row={chosen} next={data[data.indexOf(chosen) + 1]} /></div>
    </div>
  );
}

function Text({ children }: { children: string }) {
  return <>{children.trim().split(/\n\s*\n/).map((p, i) => <p key={i} className="mt-2 max-w-[68ch]"><Rich text={p.replace(/\n/g, " ")} /></p>)}</>;
}

const Section = ({ title, children }: { title: string; children: React.ReactNode }) => <section className="border-t border-rule pt-5"><h2>{title}</h2>{children}</section>;

function Lesson({ row, next }: { row: ConceptRow; next?: ConceptRow }) {
  const { summary, map } = useProject();
  const { data, error, reload } = useData<Concept>(projectUrl(summary.id, `/learn/${row.id}`));
  if (error) return <Problem text={error} retry={reload} />;
  if (!data) return <Loading />;
  const block = (text: string): CodeBlock => ({ file: "", start: 1, lines: text.trim().split("\n") });
  return (
    <article className="min-w-0 space-y-7">
      <div>
        <Title sub={data.short}>{data.title}</Title>
        {row.needs.length > 0 && <p className="mt-2 text-small text-muted">Builds on: {row.needs.join(", ")}</p>}
      </div>
      <Section title="The basics"><Diagram concept={data.id} /><Text>{data.basic}</Text><div className="mt-3"><Code block={block(data.example)} label="Example" /></div><p className="mt-1 text-small text-muted">A general example, not from your project.</p></Section>
      <Section title="In your project">
        {data.places.length === 0 && <p className="mt-2">Your project does not use this directly. It is here because the next lessons build on it.</p>}
        <div className="mt-2 space-y-5">
          {data.places.map((p) => (
            <div key={`${p.file}${p.line}`} data-hue={map.hueOf(p.file)} className="rounded-panel border-2 border-full bg-tint p-4">
              <div className="mb-2.5 flex flex-wrap items-center gap-x-3 gap-y-1"><h3 className="flex items-center gap-2"><Dot hue={map.hueOf(p.file)} />{p.text}</h3><FromCode file={p.file} line={p.line} />
                {p.node && <a className="text-small font-semibold" href={link(summary.id, "map", { node: p.node })}>Show on the map</a>}</div>
              <Code block={p.code} className="max-h-72" />
            </div>
          ))}
        </div>
      </Section>
      <Section title="In an interview">
        <p className="mt-1 text-muted">Say your answer out loud first. Then open the points.</p>
        <div className="mt-3 space-y-3">{data.interview.map((q) => <InterviewItem key={q.question} item={q} />)}</div>
        <div className="mt-5 grid gap-5 md:grid-cols-2">
          <div><h3>Trade-offs</h3><ul className="mt-1 list-disc space-y-1 pl-5">{data.tradeoffs.map((t) => <li key={t}><Rich text={t} /></li>)}</ul></div>
          <div><h3>When not to use it</h3><ul className="mt-1 list-disc space-y-1 pl-5">{data.when_not.map((t) => <li key={t}><Rich text={t} /></li>)}</ul></div>
        </div>
      </Section>
      <details className="border-t border-rule pt-4"><summary className="font-head text-[1.25rem] font-bold">Go deeper</summary><Text>{data.deeper}</Text></details>
      <footer className="border-t border-rule pt-3 text-small text-muted">
        Checked against: {data.sources.map((s, i) => <span key={s.url}>{i > 0 && ", "}<a href={s.url} target="_blank" rel="noreferrer">{s.title}</a></span>)}
        <div className="mt-4 flex flex-wrap gap-2 text-base">{next && <a className="btn btn-go" href={link(summary.id, "learn", { concept: next.id })}>Next: {next.title}</a>}<a className="btn" href={link(summary.id, "practice")}>Practise on your code</a></div>
      </footer>
    </article>
  );
}

function InterviewItem({ item }: { item: Concept["interview"][number] }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="panel p-4">
      <h3><Rich text={item.question} /></h3>
      <button className="btn btn-small mt-2" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Hide the points" : "Show the points"}</button>
      {open && <div className="mt-3"><p className="font-semibold">A strong answer</p><ul className="list-disc pl-5">{item.strong.map((s) => <li key={s}><Rich text={s} /></li>)}</ul><p className="mt-2 font-semibold">A weak answer</p><p><Rich text={item.weak} /></p></div>}
    </div>
  );
}
