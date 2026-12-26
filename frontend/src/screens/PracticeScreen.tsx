import { useMemo, useRef, useState } from "react";
import { Atlas, IslandView, type Mark as MapMark, type Paint, type Way } from "../components/Atlas";
import { Icon } from "../components/Icon";
import { Rich } from "../components/Rich";
import { Chain, Dot, Empty, FromCode, Loading, Problem, STATE_NAMES, StateMark, Title } from "../components/ui";
import { messageOf, post, projectUrl, query, useData, type Evidence, type Option, type Question, type State, type Verdict } from "../lib/api";
import type { MapView, ProjectMap } from "../lib/mapModel";
import { nextMove, useProject } from "../lib/project";
import { go, link } from "../lib/router";
import { Credit, nameOf } from "./BreakScreen";

const KIND_NAMES: Record<string, string> = {
  locate: "Find it", next: "Next step", trace: "Put in order", crash: "What breaks", delete: "What breaks", signature: "What must change",
  value: "Real value", dependency: "Outside package", route: "Graph route",
};
const VIEW: MapView = { opened: [], tests: false, services: false };
interface Result { question: Question; verdict: Verdict }

export function PracticeScreen({ params }: { params: URLSearchParams }) {
  const { summary, reload } = useProject();
  const node = params.get("node");
  const session = useData<{ seed: number; questions: Question[] }>(projectUrl(summary.id, `/practice${query(node ? { size: "5", node } : { size: "5" })}`));
  const [results, setResults] = useState<Result[]>([]);
  const [at, setAt] = useState(0);
  if (session.error) return <div className="p-6"><Problem text={session.error} retry={session.reload} /></div>;
  if (!session.data) return <Loading text="Choosing questions" />;
  const { questions, seed } = session.data;
  if (questions.length === 0) {
    return <Empty icon="practice" title="No fair question here"><p>OwnIt found nothing here that it can check with certainty, so it asks nothing.</p><a className="btn btn-go" href={link(summary.id, "map")}>Back to the map</a></Empty>;
  }
  const question = questions[at];
  if (!question) return <Finish results={results} again={() => { setAt(0); setResults([]); session.reload(); }} />;
  return (
    <div className="mx-auto max-w-6xl p-4 lg:p-7">
      <ol aria-label="Progress" className="mb-6 flex gap-1.5">
        {questions.map((q, i) => {
          const done = results[i];
          return (
            <li key={`${q.id}${i}`} aria-label={`Question ${i + 1}: ${done ? (done.verdict.correct ? "correct" : "missed") : i === at ? "now" : "to come"}`}
              className={`flex h-6 max-w-28 flex-1 items-center justify-center rounded-[6px] border-[1.75px] ${done ? (done.verdict.correct ? "border-ink bg-ink text-card" : "border-ink bg-card") : i === at ? "border-ink bg-quiet" : "border-dashed border-quiet-line"}`}>
              {done && <Icon name={done.verdict.correct ? "check" : "cross"} size={14} weight={3} />}
            </li>
          );
        })}
      </ol>
      <QuestionCard key={`${seed}|${question.id}|${at}`} question={question} seed={seed} place={`Question ${at + 1} of ${questions.length}`}
        answered={(verdict) => { setResults((r) => [...r, { question, verdict }]); reload(); }} next={() => { setAt(at + 1); document.getElementById("content")?.scrollTo(0, 0); window.scrollTo(0, 0); }} last={at === questions.length - 1} />
    </div>
  );
}

const files = (map: ProjectMap, question: Question) => question.covers.concat(question.target).flatMap((id) => map.byId.get(id)?.file ?? []);

/** The part of the map that the question is about. For "find it" that would be the answer, so the whole map stands there instead. */
function Place({ question, verdict }: { question: Question; verdict: Verdict | null }) {
  const { map } = useProject();
  const file = files(map, question)[0];
  const main = question.covers[0] ?? question.target;
  const island = useMemo(() => (file && map.items(file).length > 0 ? map.closeUp(file, 9, main) : null), [map, file, main]);
  const fresh = useMemo(() => new Set(verdict?.changes.filter((c) => c.after === "owned" && c.before !== "owned").map((c) => c.id)), [verdict]);
  if (question.kind === "locate" && !verdict) return <figure><Atlas map={map} view={VIEW} mode="still" label="Map of your project" className="overflow-hidden rounded-panel" /><figcaption className="mt-2 text-small text-muted">Your whole map. Where would you look?</figcaption></figure>;
  if (!island || !file) return null;
  return <figure><IslandView island={island} fresh={fresh} label={`${file} and its functions`} /><figcaption className="mt-2 text-small text-muted"><code>{file}</code> in {map.land(file)?.name}</figcaption></figure>;
}

function QuestionCard({ question, seed, place, answered, next, last }: { question: Question; seed: number; place: string; answered: (verdict: Verdict) => void; next: () => void; last: boolean }) {
  const { summary, map } = useProject();
  const [given, setGiven] = useState<string[]>(question.mode === "order" ? question.options.map((o) => o.id) : []);
  const [verdict, setVerdict] = useState<Verdict | null>(null);
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  const outcome = useRef<HTMLHeadingElement>(null);
  const submit = () => {
    setSending(true);
    setError("");
    post<Verdict>(projectUrl(summary.id, "/answer"), { question: question.id, seed, answer: given }).then((v) => {
      setVerdict(v);
      answered(v);
      window.setTimeout(() => outcome.current?.focus(), 0);
    }, (e: unknown) => setError(messageOf(e))).finally(() => setSending(false));
  };
  const pick = (id: string) => setGiven((now) => {
    if (question.mode === "single") return [id];
    if (id === "none") return now.includes(id) ? [] : [id];
    return now.includes(id) ? now.filter((g) => g !== id) : [...now.filter((g) => g !== "none"), id];
  });
  const gained = verdict?.changes.find((c) => c.after === "owned" && c.before !== "owned");
  return (
    <div className="grid gap-x-10 gap-y-7 *:min-w-0 lg:grid-cols-[minmax(0,1.12fr)_minmax(0,1fr)]">
      <form onSubmit={(e) => { e.preventDefault(); if (!verdict) submit(); }}>
        <p className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-small text-muted"><span>{place}</span><span>{KIND_NAMES[question.kind]}</span><FromCode /></p>
        <Title className="mb-5" sub={question.mode === "multi" ? "Choose all that apply." : question.mode === "order" ? "Move the functions into the right order." : undefined}><span className="leading-[1.2] break-words"><Rich text={question.prompt} /></span></Title>
        {question.mode === "order"
          ? <Order options={question.options} given={given} change={setGiven} verdict={verdict} />
          : (
            <fieldset disabled={verdict !== null || sending} className="space-y-2">
              <legend className="sr-only">Answers</legend>
              {question.options.map((o) => (
                <label key={o.id} className={`pick ${verdict ? "" : "cursor-pointer"}`}>
                  <input type={question.mode === "single" ? "radio" : "checkbox"} name="answer" checked={given.includes(o.id)} onChange={() => pick(o.id)} />
                  <span className="min-w-0 flex-1"><span className="font-semibold break-words">{o.label}</span>{o.detail && <span className="block text-small break-words text-muted">{o.detail}</span>}{verdict && <Mark option={o} verdict={verdict} given={given} />}</span>
                </label>
              ))}
            </fieldset>
          )}
        {error && <div className="mt-3"><Problem text={error} /></div>}
        {!verdict && <button className="btn btn-go mt-5 px-6! text-lead max-sm:w-full" disabled={sending || given.length === 0}>{sending ? "Checking…" : "Check my answer"}</button>}
      </form>
      <div className="space-y-5 max-lg:order-1">
        {verdict && (verdict.correct
          ? <div data-hue={map.hueOf(gained?.id ?? files(map, question)[0] ?? "")} className="cheer flex items-center gap-4 rounded-panel bg-full p-4 text-on data-[hue=none]:bg-ink data-[hue=none]:text-card">
              <span className="cheer-stamp grid h-12 w-12 flex-none place-items-center rounded-full bg-on text-full"><Icon name="check" size={28} weight={3.4} /></span>
              <h2 ref={outcome} tabIndex={-1} className="text-title! break-words">Correct{gained && <>. <span className="break-all">{gained.name}</span> is yours now.</>}</h2></div>
          : <div><h2 ref={outcome} tabIndex={-1} className="text-title!">{verdict.right.length > 0 ? "Partly right" : "Not this time"}</h2>
              <p className="mt-1">{verdict.right.length > 0 ? "Only a fully correct answer counts as proof. " : ""}The reason is below. This comes back later, asked in another way.</p></div>)}
        {verdict && <Credit result={verdict} />}
        <Place question={question} verdict={verdict} />
        {verdict && <Explanation question={question} verdict={verdict} />}
        {verdict && <div className="sticky bottom-0 bg-card py-3"><button className="btn btn-go w-full text-lead" onClick={next}>{last ? "Finish" : "Next question"}<Icon name="next" /></button></div>}
      </div>
    </div>
  );
}

function Mark({ option, verdict, given }: { option: Option; verdict: Verdict; given: string[] }) {
  const right = verdict.answer.includes(option.id);
  const chose = given.includes(option.id);
  if (!right && !chose) return null;
  return <span className={`mt-1 flex gap-1.5 text-small font-bold ${right ? "" : "text-fail"}`}><Icon name={right ? "check" : "cross"} size={16} weight={3} className="mt-0.5" />{right ? (chose ? "Right" : "You missed this one") : `Wrong${verdict.notes[option.id] ? `: ${verdict.notes[option.id]}` : ""}`}</span>;
}

function Order({ options, given, change, verdict }: { options: Option[]; given: string[]; change: (next: string[]) => void; verdict: Verdict | null }) {
  const list = useRef<HTMLOListElement>(null);
  const move = (from: number, by: number) => {
    const next = [...given];
    const [item] = next.splice(from, 1);
    next.splice(from + by, 0, item!);
    change(next);
    window.setTimeout(() => list.current?.children[from + by]?.querySelector<HTMLButtonElement>(`[data-by="${by}"]:not(:disabled), button:not(:disabled)`)?.focus(), 0);
  };
  return (
    <ol ref={list} className="space-y-2">
      {given.map((id, i) => {
        const option = options.find((o) => o.id === id)!;
        const place = verdict ? verdict.answer.indexOf(id) + 1 : 0;
        return (
          <li key={id} className="pick items-center!">
            <span className="grid h-8 w-8 flex-none place-items-center rounded-full bg-ink font-bold text-card">{i + 1}</span>
            <span className="min-w-0 flex-1"><span className="font-semibold break-words">{option.label}</span>{option.detail && <span className="block text-small break-words text-muted">{option.detail}</span>}
              {verdict && <span className={`flex items-center gap-1.5 text-small font-bold ${place === i + 1 ? "" : "text-fail"}`}><Icon name={place === i + 1 ? "check" : "cross"} size={15} weight={3} />{place === i + 1 ? "Right place" : `Should be number ${place}`}</span>}</span>
            {!verdict && <span className="flex flex-none gap-1">
              <button type="button" data-by="-1" className="btn btn-small px-2!" disabled={i === 0} onClick={() => move(i, -1)} aria-label={`Move ${option.label} up`}><Icon name="up" /></button>
              <button type="button" data-by="1" className="btn btn-small px-2!" disabled={i === given.length - 1} onClick={() => move(i, 1)} aria-label={`Move ${option.label} down`}><Icon name="down" /></button>
            </span>}
          </li>
        );
      })}
    </ol>
  );
}

function grouped(steps: Evidence[]): [string, Evidence[]][] {
  const found = new Map<string, Evidence[]>();
  for (const step of steps) found.set(step.for ?? "", [...(found.get(step.for ?? "") ?? []), step]);
  return [...found];
}

/** The reasons in words, and the way on the map if it goes through several files. */
function Explanation({ question, verdict }: { question: Question; verdict: Verdict }) {
  const { map } = useProject();
  const groups = useMemo(() => grouped(verdict.explanation), [verdict]);
  const paint = useMemo(() => {
    const main = question.covers[0] ?? question.target;
    const breaks = question.kind === "crash" || question.kind === "delete";
    if (!breaks && question.kind !== "next" && question.kind !== "trace") return null;
    const marks = new Map<string, MapMark>([[main, { tone: breaks ? "target" : "now", text: nameOf(map, main), words: breaks ? "breaks here" : "starts here" }]]);
    const ways: Way[] = [];
    groups.forEach(([, steps]) => {
      let from = main;
      steps.forEach((s) => {
        if (!s.id || s.id === from || !map.byId.has(s.id)) return;
        ways.push({ from, to: s.id, look: breaks ? "fail" : "trail" });
        if (!marks.has(s.id)) marks.set(s.id, { tone: breaks ? "fail" : "trail", text: nameOf(map, s.id), words: breaks ? "fails" : "on the way" });
        if (question.kind !== "next") from = s.id;
      });
    });
    const places = new Set([...marks.keys()].map((id) => map.byId.get(id)?.file).filter(Boolean));
    return places.size > 1 ? { paint: { quiet: breaks ? "grey" : "pale", marks, ways } satisfies Paint, need: [...places] as string[] } : null;
  }, [groups, question, map]);
  const view = useMemo(() => ({ ...VIEW, need: paint?.need.slice(0, 8) }), [paint]);
  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2"><h2>Why</h2><FromCode /></div>
      {paint && <Atlas map={map} view={view} paint={paint.paint} mode="still" label="The same explanation on the map" className="hidden overflow-hidden rounded-panel md:flex" />}
      {groups.map(([id, steps]) => <div key={id}>{groups.length > 1 && id && <p className="mb-1.5 font-semibold break-words">{nameOf(map, id)}</p>}<Chain steps={steps} /></div>)}
    </section>
  );
}

/** What the five answers changed, what was missed and why, and one next step. */
function Finish({ results, again }: { results: Result[]; again: () => void }) {
  const context = useProject();
  const { summary, map } = context;
  const missed = results.filter((r) => !r.verdict.correct);
  const right = results.length - missed.length;
  const changes = useMemo(() => {
    const all = new Map<string, { id: string; name: string; before: State; after: State }>();
    for (const { verdict } of results) for (const c of verdict.changes) all.set(c.id, { ...c, before: all.get(c.id)?.before ?? c.before });
    return [...all.values()].filter((c) => c.before !== c.after);
  }, [results]);
  const touched = useMemo(() => new Set(changes.map((c) => map.byId.get(c.id)?.file ?? "")), [changes, map]);
  const fresh = useMemo(() => new Set(changes.filter((c) => c.after === "owned").map((c) => map.byId.get(c.id)?.file ?? "")), [changes, map]);
  const view = useMemo(() => ({ ...VIEW, need: [...touched].filter(Boolean) }), [touched]);
  const move = nextMove(context);
  return (
    <div className="mx-auto max-w-6xl p-4 lg:p-7">
      <Title sub={missed.length === 0 ? "Go on while it is fresh." : "What you missed comes back later, asked in another way."}>{right} of {results.length} correct</Title>
      <div className="mt-6 grid gap-8 *:min-w-0 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
        <section>
          <h2>{changes.length > 0 ? "What changed on your map" : "Your map stays as it is"}</h2>
          {changes.length === 0 && <p className="mt-1">{right > 0 ? "Your correct answers were about things you had already proven this way." : "Only correct answers change it. Read the reasons, then try again."}</p>}
          <ul className="mt-3 space-y-2">{changes.map((c) => (
            <li key={c.id} className="flex flex-wrap items-center gap-x-2.5 gap-y-1"><StateMark state={c.after} hue={map.hueOf(c.id)} /><span className="font-semibold break-all">{c.name}</span><span className="text-small text-muted">{STATE_NAMES[c.before].toLowerCase()} to {STATE_NAMES[c.after].toLowerCase()}</span></li>))}</ul>
          <Atlas map={map} view={view} mode="still" label="Your map now" fresh={fresh} fits={changes.length > 0 ? (p) => touched.has(p.id) : undefined} className="mt-4 overflow-hidden rounded-panel" />
          <p className="mt-2 text-small text-muted">You own {summary.ownership.counts.owned} of {summary.ownership.core} core functions. Your ownership is {summary.ownership.score}%.</p>
        </section>
        <div className="space-y-6 max-lg:order-first">
          <div className="next"><h2>{move.title}</h2><p className="mt-1">{move.why}</p>
            <button className="btn" onClick={() => { again(); go(move.href); }}>{move.button}</button></div>
          <div className="flex flex-wrap gap-2"><button className="btn btn-small" onClick={again}>5 more questions</button><a className="btn btn-small" href={link(summary.id, "map")}>See my map</a></div>
          {missed.length > 0 && (
            <section><h2>What you missed</h2>
              <ul className="mt-2 space-y-3">
                {missed.map(({ question, verdict }) => {
                  const answer = verdict.answer.map((id) => question.options.find((o) => o.id === id)?.label ?? nameOf(map, id));
                  return (
                    <li key={question.id} className="panel p-4">
                      <h3 className="flex gap-2.5"><span className="mt-1"><Dot hue={map.hueOf(files(map, question)[0] ?? "")} /></span><span className="min-w-0 break-words"><Rich text={question.prompt} /></span></h3>
                      <p className="mt-2 break-words"><span className="text-muted">Right answer: </span><strong>{answer.length > 0 ? answer.join(question.mode === "order" ? ", then " : ", ") : "none of them"}</strong></p>
                      <details className="mt-2"><summary className="font-semibold">Why</summary><div className="mt-3 space-y-3">{grouped(verdict.explanation).map(([id, steps]) => <Chain key={id} steps={steps} />)}</div></details>
                    </li>
                  );
                })}
              </ul>
            </section>
          )}
        </div>
      </div>
    </div>
  );
}
