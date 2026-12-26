import { Atlas } from "../components/Atlas";
import { Icon } from "../components/Icon";
import { FromCode, Loading, Meter, Problem, STATE_NAMES, StateMark, Title } from "../components/ui";
import { projectUrl, useData, type Evidence, type Ownership, type State } from "../lib/api";
import { nextMove, useProject } from "../lib/project";
import { link } from "../lib/router";
import { Rich } from "../components/Rich";

interface Row { id: string; name: string; file: string; line: number; state: State; missed?: number }
interface Report {
  ownership: Ownership; answers: number; correct: number; strong: Row[]; practised: Row[]; weak: Row[];
  cards: { id: string; question: string; why: string; evidence: Evidence[]; right_when: string; concept: string; sure: boolean }[];
  questions: string[]; readiness: { score: number; answered: number; by: string } | null; next: { screen: string; title: string; why: string };
}

const VIEW = { opened: [], tests: false, services: false };

export function ReportScreen() {
  const { summary, map } = useProject();
  const { data, error, reload } = useData<Report>(projectUrl(summary.id, "/report"));
  if (error) return <div className="p-6"><Problem text={error} retry={reload} /></div>;
  if (!data) return <Loading text="Writing your report" />;
  const { ownership: own } = data;
  const move = nextMove({ summary, map });
  return (
    <div>
      <section aria-label="Your map" className="bg-sea print:bg-transparent">
        <div className="mx-auto max-w-6xl px-4 pt-6 pb-5 lg:px-7">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <Title sub={<span className="text-ink">{data.correct} of {data.answers} answers correct so far. {data.readiness ? `Interview practice: ${data.readiness.score}% (${data.readiness.by}), which never changes ownership.` : "No finished interview yet."}</span>}>What you own in {summary.name}</Title>
            <a className="btn print:hidden" href={projectUrl(summary.id, "/report.md")} download="ownit-report.md"><Icon name="save" />Save as Markdown</a>
          </div>
          <div className="mt-5 grid items-center gap-x-6 gap-y-2 sm:grid-cols-[auto_1fr]">
            <p className="font-head text-[4.2rem] leading-none font-extrabold tabular-nums">{own.core > 0 ? `${own.score}%` : "No score"}</p>
            <div><Meter big ownership={own} lands={map.lands} />
              <dl className="mt-2.5 flex flex-wrap gap-x-5 gap-y-1 text-small font-semibold">{(["owned", "practised", "seen", "unknown"] as const).map((s) => <div key={s} className="flex items-center gap-1.5"><StateMark state={s} hue="teal" /><dt>{STATE_NAMES[s]}</dt><dd className="tabular-nums">{own.counts[s]}</dd></div>)}</dl></div>
          </div>
          {map.files.length > 0 && <Atlas map={map} view={VIEW} mode="still" label="Your map now" className="mt-3" />}
        </div>
      </section>
      <div className="mx-auto max-w-6xl space-y-10 px-4 py-8 lg:px-7">
      <section className="next flex flex-wrap items-center justify-between gap-x-6 print:hidden"><div className="min-w-0"><h2>{move.title}</h2><p className="mt-1">{move.why}</p></div><a className="btn mt-0! max-sm:mt-3!" href={move.href}>{move.button}</a></section>
      <div className="grid gap-8 md:grid-cols-2">
        <Rows title="Strong" rows={data.strong} empty={own.core > 0 ? "Nothing yet. Answer two different kinds of question about one function." : "OwnIt cannot say this for such a small project."} />
        <Rows title="Work on these first" rows={data.weak} empty={own.core > 0 ? "Nothing left. The whole map is yours." : "This project has too little code to build fair questions, so there is nothing to prove."} practise />
      </div>
      <section>
        <h2>Choices you may have to defend</h2>
        {data.cards.length === 0 ? <p className="mt-1">Our rules found nothing to question. An interviewer still may.</p> : (
          <div className="mt-3 grid gap-4 md:grid-cols-2">
            {data.cards.map((c) => (
              <article key={c.id} className="panel space-y-2.5 p-5 break-inside-avoid">
                {!c.sure && <p className="inline-block rounded-[5px] border-[1.5px] border-dashed border-ink px-1.5 text-tiny font-bold">Worth checking</p>}
                <h3><Rich text={c.question} /></h3><p>{c.why}</p>
                <FromCode /><ul className="text-small">{c.evidence.map((e, i) => <li key={i}>{e.text} <code className="text-muted">{e.file}:{e.line}</code></li>)}</ul>
                <p className="text-small"><strong>It is the right choice when:</strong> {c.right_when}</p>
                {c.concept && <a className="text-small" href={link(summary.id, "learn", { concept: c.concept })}>Read the lesson</a>}
              </article>
            ))}
          </div>
        )}
      </section>
      <section><h2>Likely interview questions</h2><ol className="mt-2 list-decimal space-y-1.5 pl-6">{data.questions.map((q) => <li key={q}><Rich text={q} /></li>)}</ol></section>
      <details className="text-small"><summary className="font-semibold">How the score works</summary><p className="mt-1.5 max-w-[65ch]">The score is the share of importance you own: {own.owned_weight} of {own.total_weight} points. A function that many requests reach, or that much code depends on, is worth more.</p></details>
      </div>
    </div>
  );
}

function Rows({ title, rows, empty, practise = false }: { title: string; rows: Row[]; empty: string; practise?: boolean }) {
  const { summary, map } = useProject();
  return (
    <section className="min-w-0">
      <h2>{title}</h2>
      {rows.length === 0 ? <p className="mt-1 text-muted">{empty}</p> : (
        <ul className="mt-2 divide-y divide-rule border-y border-rule">
          {rows.map((r) => (
            <li key={r.id} className="flex items-center gap-2 py-2"><StateMark state={r.state} hue={map.hueOf(r.id)} />
              <div className="min-w-0 flex-1"><a className="block truncate font-semibold" href={link(summary.id, "map", { node: r.id })}>{r.name}</a><span className="text-small text-muted">{r.file}{r.missed ? `, missed ${r.missed} ${r.missed === 1 ? "time" : "times"}` : ""}</span></div>
              {practise && <a className="btn btn-small print:hidden" aria-label={`Practise ${r.name}`} href={link(summary.id, "practice", { node: r.id })}>Practise</a>}</li>
          ))}
        </ul>
      )}
    </section>
  );
}
