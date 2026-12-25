import { FromCode, Loading, Problem, STATE_NAMES, StateMark, Title } from "../components/ui";
import { projectUrl, useData, type Evidence, type Ownership, type State } from "../lib/api";
import { useProject } from "../lib/project";
import { link } from "../lib/router";
import { Rich } from "../components/Rich";

interface Row { id: string; name: string; file: string; line: number; state: State; missed?: number }
interface Report {
  ownership: Ownership; answers: number; correct: number; strong: Row[]; practised: Row[]; weak: Row[];
  cards: { id: string; question: string; why: string; evidence: Evidence[]; right_when: string; concept: string; sure: boolean }[];
  questions: string[]; readiness: { score: number; answered: number; by: string } | null; next: { screen: string; title: string; why: string };
}

export function ReportScreen() {
  const { summary } = useProject();
  const { data, error, reload } = useData<Report>(projectUrl(summary.id, "/report"));
  if (error) return <div className="p-6"><Problem text={error} retry={reload} /></div>;
  if (!data) return <Loading text="Writing your report" />;
  const { ownership: own } = data;
  return (
    <div className="mx-auto max-w-5xl space-y-8 p-4 md:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <Title sub={`${data.correct} of ${data.answers} answers correct so far.`}>What you own in {summary.name}</Title>
        <a className="btn" href={projectUrl(summary.id, "/report.md")} download="ownit-report.md">Save as Markdown</a>
      </div>
      <section className="grid gap-6 border-y border-ink py-5 md:grid-cols-[auto_1fr]">
        <p className="font-head text-7xl font-bold leading-none">{own.score}%<span className="block font-sans text-base font-normal text-pencil">ownership</span></p>
        <div>
          <p>The score is the share of importance you own: <strong>{own.owned_weight}</strong> of <strong>{own.total_weight}</strong> points. A function that many requests reach, or that much code depends on, is worth more.</p>
          <dl className="mt-3 flex flex-wrap gap-x-6 gap-y-1">{(["owned", "practised", "seen", "unknown"] as const).map((s) => <div key={s} className="flex items-center gap-1.5"><StateMark state={s} /><dt>{STATE_NAMES[s]}</dt><dd className="font-mono">{own.counts[s]}</dd></div>)}</dl>
          <p className="mt-3 text-sm text-pencil">{data.readiness ? `Interview practice: ${data.readiness.score}% (${data.readiness.by}). This is advice and never changes ownership.` : "No finished interview yet."}</p>
        </div>
      </section>
      <section className="flex flex-wrap items-center justify-between gap-3 bg-water-soft p-4"><div><h2>Next: {data.next.title}</h2><p className="text-sm">{data.next.why}</p></div><a className="btn btn-main" href={link(summary.id, data.next.screen)}>Go</a></section>
      <div className="grid gap-8 md:grid-cols-2">
        <Rows title="Strong" rows={data.strong} empty="Nothing yet. Answer two different kinds of question about one function." />
        <Rows title="Work on these first" rows={data.weak} empty="Nothing left. Your map is inked." practise />
      </div>
      <section>
        <h2>Do you need this?</h2>
        {data.cards.length === 0 ? <p className="mt-1">Our rules found nothing to question. An interviewer still may.</p> : (
          <div className="mt-3 grid gap-4 md:grid-cols-2">
            {data.cards.map((c) => (
              <article key={c.id} className="sheet space-y-2 p-4">
                {!c.sure && <p className="inline-block border border-dashed border-ochre px-1.5 text-sm text-ochre">Worth checking</p>}
                <h3><Rich text={c.question} /></h3><p>{c.why}</p>
                <FromCode /><ul className="text-sm">{c.evidence.map((e, i) => <li key={i}>{e.text} <code className="text-pencil">{e.file}:{e.line}</code></li>)}</ul>
                <p className="text-sm"><strong>It is the right choice when:</strong> {c.right_when}</p>
                {c.concept && <a className="text-sm" href={link(summary.id, "learn", { concept: c.concept })}>Read the lesson</a>}
              </article>
            ))}
          </div>
        )}
      </section>
      <section><h2>Likely interview questions</h2><ol className="mt-2 list-decimal space-y-1.5 pl-6">{data.questions.map((q) => <li key={q}><Rich text={q} /></li>)}</ol></section>
    </div>
  );
}

function Rows({ title, rows, empty, practise = false }: { title: string; rows: Row[]; empty: string; practise?: boolean }) {
  const { summary } = useProject();
  return (
    <section>
      <h2>{title}</h2>
      {rows.length === 0 ? <p className="mt-1 text-pencil">{empty}</p> : (
        <ul className="mt-2 divide-y divide-line border-y border-line">
          {rows.map((r) => (
            <li key={r.id} className="flex items-center gap-2 py-2"><StateMark state={r.state} />
              <div className="min-w-0 flex-1"><a className="block truncate font-mono text-[14px]" href={link(summary.id, "map", { node: r.id })}>{r.name}</a><span className="text-sm text-pencil">{r.file}{r.missed ? `, missed ${r.missed} ${r.missed === 1 ? "time" : "times"}` : ""}</span></div>
              {practise && <a className="btn btn-small" aria-label={`Practise ${r.name}`} href={link(summary.id, "practice", { node: r.id })}>Practise</a>}</li>
          ))}
        </ul>
      )}
    </section>
  );
}
