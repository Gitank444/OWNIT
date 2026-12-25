import { useState } from "react";
import { Code, FromCode, Loading, Problem, Title } from "../components/ui";
import { projectUrl, useData, type CodeBlock } from "../lib/api";
import { useProject } from "../lib/project";
import { link } from "../lib/router";
import { Rich } from "../components/Rich";

interface ConceptRow { id: string; title: string; short: string; places: number; needs: string[] }
interface Concept {
  id: string; title: string; short: string; basic: string; example: string; tradeoffs: string[]; when_not: string[]; deeper: string;
  interview: { question: string; strong: string[]; weak: string }[]; sources: { title: string; url: string }[];
  places: { text: string; file: string; line: number; node: string; code: CodeBlock }[];
}

export function LearnScreen({ params }: { params: URLSearchParams }) {
  const { summary } = useProject();
  const { data, error, reload } = useData<ConceptRow[]>(projectUrl(summary.id, "/learn"));
  if (error) return <div className="p-6"><Problem text={error} retry={reload} /></div>;
  if (!data) return <Loading />;
  if (data.length === 0) {
    return <div className="mx-auto max-w-2xl p-6"><Title>Learn</Title><Problem text="OwnIt has no lesson for the techniques in this project yet."><a className="btn btn-small" href={link(summary.id, "practice")}>Go to practice</a></Problem></div>;
  }
  const chosen = data.find((c) => c.id === params.get("concept")) ?? data[0]!;
  return (
    <div className="mx-auto grid max-w-6xl gap-6 p-4 md:p-6 lg:grid-cols-[15rem_minmax(0,1fr)]">
      <nav aria-label="Concepts">
        <h2 className="text-base!">In this project</h2>
        <p className="mb-2 text-sm text-pencil">In a good order to learn.</p>
        <ol className="flex flex-wrap gap-1 lg:block lg:space-y-0.5">
          {data.map((c, i) => (
            <li key={c.id}><a href={link(summary.id, "learn", { concept: c.id })} aria-current={c === chosen ? "page" : undefined}
              className="block border-l-4 border-transparent px-3 py-1.5 text-ink no-underline hover:bg-water-soft aria-[current=page]:border-water aria-[current=page]:bg-water-soft aria-[current=page]:font-semibold"><span className="mr-1.5 text-pencil">{i + 1}.</span>{c.title}</a></li>
          ))}
        </ol>
      </nav>
      <Lesson key={chosen.id} row={chosen} next={data[data.indexOf(chosen) + 1]} />
    </div>
  );
}

function Text({ children }: { children: string }) {
  return <>{children.trim().split(/\n\s*\n/).map((p, i) => <p key={i} className="mt-2 max-w-[68ch]"><Rich text={p.replace(/\n/g, " ")} /></p>)}</>;
}

const Section = ({ title, children }: { title: string; children: React.ReactNode }) => <section className="border-t border-line pt-4"><h2>{title}</h2>{children}</section>;

function Lesson({ row, next }: { row: ConceptRow; next?: ConceptRow }) {
  const { summary } = useProject();
  const { data, error, reload } = useData<Concept>(projectUrl(summary.id, `/learn/${row.id}`));
  if (error) return <Problem text={error} retry={reload} />;
  if (!data) return <Loading />;
  const block = (text: string): CodeBlock => ({ file: "", start: 1, lines: text.trim().split("\n") });
  return (
    <article className="min-w-0 space-y-6">
      <div>
        <Title sub={data.short}>{data.title}</Title>
        {row.needs.length > 0 && <p className="-mt-2 text-sm text-pencil">Builds on: {row.needs.join(", ")}</p>}
      </div>
      <Section title="The basics"><Text>{data.basic}</Text><div className="mt-3"><Code block={block(data.example)} label="Example" /></div><p className="mt-1 text-sm text-pencil">A general example, not from your project.</p></Section>
      <Section title="In your project">
        {data.places.length === 0 && <p className="mt-2">Your project does not use this directly. It is here because the next lessons build on it.</p>}
        <div className="mt-2 space-y-5">
          {data.places.map((p) => (
            <div key={`${p.file}${p.line}`}>
              <div className="mb-1 flex flex-wrap items-baseline gap-x-3 gap-y-1"><h3>{p.text}</h3><FromCode file={p.file} line={p.line} />
                {p.node && <a className="text-sm" href={link(summary.id, "map", { node: p.node })}>Show on the map</a>}</div>
              <Code block={p.code} className="max-h-72" />
            </div>
          ))}
        </div>
      </Section>
      <Section title="In an interview">
        <p className="mt-1 text-pencil">Say your answer out loud first. Then open the points.</p>
        <div className="mt-3 space-y-3">{data.interview.map((q) => <InterviewItem key={q.question} item={q} />)}</div>
        <div className="mt-5 grid gap-5 md:grid-cols-2">
          <div><h3>Trade-offs</h3><ul className="mt-1 list-disc space-y-1 pl-5">{data.tradeoffs.map((t) => <li key={t}><Rich text={t} /></li>)}</ul></div>
          <div><h3>When not to use it</h3><ul className="mt-1 list-disc space-y-1 pl-5">{data.when_not.map((t) => <li key={t}><Rich text={t} /></li>)}</ul></div>
        </div>
      </Section>
      <details className="border-t border-line pt-4"><summary className="cursor-pointer font-head text-xl font-bold">Go deeper</summary><Text>{data.deeper}</Text></details>
      <footer className="border-t border-line pt-3 text-sm text-pencil">
        Checked against: {data.sources.map((s, i) => <span key={s.url}>{i > 0 && ", "}<a href={s.url} target="_blank" rel="noreferrer">{s.title}</a></span>)}
        <div className="mt-4 flex flex-wrap gap-2 text-base">{next && <a className="btn btn-main" href={link(summary.id, "learn", { concept: next.id })}>Next: {next.title}</a>}<a className="btn" href={link(summary.id, "practice")}>Practise on your code</a></div>
      </footer>
    </article>
  );
}

function InterviewItem({ item }: { item: Concept["interview"][number] }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="sheet p-4">
      <h3><Rich text={item.question} /></h3>
      <button className="btn btn-small mt-2" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Hide the points" : "Show the points"}</button>
      {open && <div className="mt-3"><p className="font-semibold">A strong answer</p><ul className="list-disc pl-5">{item.strong.map((s) => <li key={s}><Rich text={s} /></li>)}</ul><p className="mt-2 font-semibold">A weak answer</p><p><Rich text={item.weak} /></p></div>}
    </div>
  );
}
