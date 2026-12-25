import { useMemo, useRef, useState } from "react";
import { Canvas, drawPlaces, type Painted } from "../components/Canvas";
import { Chain, FromCode, Loading, Problem, Title } from "../components/ui";
import { messageOf, post, projectUrl, query, useData, type Option, type Question, type Verdict } from "../lib/api";
import { useProject } from "../lib/project";
import { link } from "../lib/router";
import { Credit } from "./BreakScreen";

const KIND_NAMES: Record<string, string> = {
  locate: "Find it", next: "Next step", trace: "Put in order", crash: "What breaks", delete: "What breaks", signature: "What must change",
  value: "Real value", dependency: "Outside package", route: "Graph route",
};

/** `code` between backticks becomes real code. */
export function Rich({ text }: { text: string }) {
  return <>{text.split("`").map((part, i) => (i % 2 ? <code key={i} className="break-words">{part}</code> : part))}</>;
}

export function PracticeScreen({ params }: { params: URLSearchParams }) {
  const { summary, reload: reloadSummary } = useProject();
  const node = params.get("node");
  const session = useData<{ seed: number; questions: Question[] }>(projectUrl(summary.id, `/practice${query(node ? { size: "5", node } : { size: "5" })}`));
  const [results, setResults] = useState<boolean[]>([]);
  const [at, setAt] = useState(0);
  if (session.error) return <div className="p-6"><Problem text={session.error} retry={session.reload} /></div>;
  if (!session.data) return <Loading text="Choosing questions" />;
  const { questions, seed } = session.data;
  if (questions.length === 0) {
    return <div className="mx-auto max-w-2xl p-6"><Title>Practice</Title><Problem text="OwnIt found no question here that it can answer with certainty, so it asks none."><a className="btn btn-small" href={link(summary.id, "map")}>Back to the map</a></Problem></div>;
  }
  const question = questions[at];
  if (!question) {
    const right = results.filter(Boolean).length;
    return (
      <div className="mx-auto max-w-2xl p-4 md:p-8">
        <Title sub={right === results.length ? "Clean sheet. Go on while it is fresh." : "What you missed will come back later, asked in another way."}>{right} of {results.length} correct</Title>
        <p>You now own {summary.ownership.counts.owned} of {summary.ownership.core} core functions. Your ownership is {summary.ownership.score}%.</p>
        <div className="mt-5 flex flex-wrap gap-2">
          <button className="btn btn-main" onClick={() => { setAt(0); setResults([]); session.reload(); }}>5 more questions</button>
          <a className="btn" href={link(summary.id, "map")}>See my map</a>
        </div>
      </div>
    );
  }
  return (
    <QuestionCard key={`${seed}|${question.id}|${at}`} question={question} seed={seed} place={`Question ${at + 1} of ${questions.length}`}
      answered={(correct) => { setResults((r) => [...r, correct]); reloadSummary(); }} next={() => setAt(at + 1)} last={at === questions.length - 1} />
  );
}

function QuestionCard({ question, seed, place, answered, next, last }: { question: Question; seed: number; place: string; answered: (correct: boolean) => void; next: () => void; last: boolean }) {
  const { summary } = useProject();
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
      answered(v.correct);
      window.setTimeout(() => outcome.current?.focus(), 0);
    }, (e: unknown) => setError(messageOf(e))).finally(() => setSending(false));
  };
  const pick = (id: string) => setGiven((now) => {
    if (question.mode === "single") return [id];
    if (id === "none") return now.includes(id) ? [] : [id];
    return now.includes(id) ? now.filter((g) => g !== id) : [...now.filter((g) => g !== "none"), id];
  });
  return (
    <div className={`mx-auto grid gap-6 p-4 md:p-8 ${verdict ? "max-w-7xl lg:grid-cols-2" : "max-w-3xl"}`}>
      <form onSubmit={(e) => { e.preventDefault(); if (!verdict) submit(); }}>
        <p className="mb-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-pencil"><span>{place}</span><span>{KIND_NAMES[question.kind]}</span><FromCode /></p>
        <Title sub={question.mode === "multi" ? "Choose all that apply." : question.mode === "order" ? "Use the buttons to move a function up or down." : undefined}><span className="text-2xl font-semibold"><Rich text={question.prompt} /></span></Title>
        {question.mode === "order"
          ? <Order options={question.options} given={given} change={setGiven} verdict={verdict} />
          : (
            <fieldset disabled={verdict !== null || sending} className="space-y-2">
              <legend className="sr-only">Answers</legend>
              {question.options.map((o) => (
                <label key={o.id} className={`pick ${verdict ? "" : "cursor-pointer"}`}>
                  <input type={question.mode === "single" ? "radio" : "checkbox"} name="answer" checked={given.includes(o.id)} onChange={() => pick(o.id)} />
                  <span className="min-w-0 flex-1"><span className={`break-words ${o.id === "none" ? "" : "font-mono text-[14.5px]"}`}>{o.label}</span>{o.detail && <span className="block text-sm text-pencil">{o.detail}</span>}{verdict && <Mark option={o} verdict={verdict} given={given} />}</span>
                </label>
              ))}
            </fieldset>
          )}
        {error && <div className="mt-3"><Problem text={error} /></div>}
        {!verdict && <button className="btn btn-main mt-5" disabled={sending || given.length === 0}>{sending ? "Checking…" : "Check my answer"}</button>}
      </form>
      {verdict && (
        <section className="space-y-4" aria-label="Result">
          <h2 ref={outcome} tabIndex={-1} className={`text-2xl! focus:outline-none ${verdict.correct ? "text-land" : "text-flare"}`}>{verdict.correct ? "Correct" : verdict.right.length > 0 ? "Partly right" : "Not this time"}</h2>
          {!verdict.correct && verdict.right.length > 0 && <p>Only a fully correct answer counts as proof.</p>}
          <Credit result={verdict} />
          <Explanation question={question} verdict={verdict} />
          <button className="btn btn-main" onClick={next}>{last ? "Finish" : "Next question"}</button>
        </section>
      )}
    </div>
  );
}

function Mark({ option, verdict, given }: { option: Option; verdict: Verdict; given: string[] }) {
  const right = verdict.answer.includes(option.id);
  const chose = given.includes(option.id);
  if (!right && !chose) return null;
  return <span className={`mt-1 block text-sm font-semibold ${right ? "text-land" : "text-flare"}`}>{right ? (chose ? "✓ Right" : "✓ You missed this one") : `✕ Wrong${verdict.notes[option.id] ? `: ${verdict.notes[option.id]}` : ""}`}</span>;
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
            <span className="w-6 flex-none text-center font-mono">{i + 1}</span>
            <span className="min-w-0 flex-1"><span className="break-words font-mono text-[14.5px]">{option.label}</span>{option.detail && <span className="block text-sm text-pencil">{option.detail}</span>}
              {verdict && <span className={`text-sm font-semibold ${place === i + 1 ? "text-land" : "text-flare"}`}>{place === i + 1 ? "✓ Right place" : `✕ Should be number ${place}`}</span>}</span>
            {!verdict && <span className="flex flex-none gap-1">
              <button type="button" data-by="-1" className="btn btn-small" disabled={i === 0} onClick={() => move(i, -1)} aria-label={`Move ${option.label} up`}>Up</button>
              <button type="button" data-by="1" className="btn btn-small" disabled={i === given.length - 1} onClick={() => move(i, 1)} aria-label={`Move ${option.label} down`}>Down</button>
            </span>}
          </li>
        );
      })}
    </ol>
  );
}

function nameOf(id: string): string {
  return id.includes("::") ? id.split("::")[1]! : id.includes("#") ? id.split("#").at(-1)! : id.replace(/^(pkg|main|script|command|startup):/, "");
}

/** The reasons in words, and the same reasons on the map. */
function Explanation({ question, verdict }: { question: Question; verdict: Verdict }) {
  const groups = useMemo(() => {
    const found = new Map<string, Verdict["explanation"]>();
    for (const step of verdict.explanation) found.set(step.for ?? "", [...(found.get(step.for ?? "") ?? []), step]);
    return [...found];
  }, [verdict]);
  const { drawing, painted } = useMemo(() => {
    const kind = (id: string) => (id.includes("::") ? "function" : id.includes("#") ? "graph_node" : /^(GET|POST|PUT|PATCH|DELETE|WS|HEAD|OPTIONS|ANY) /.test(id) ? "endpoint" : id.startsWith("pkg:") ? "package" : "file");
    const place = (id: string, file: string) => ({ id, name: nameOf(id), kind: kind(id), file: id.includes("::") ? id.split("::")[0]! : file });
    const places = [], links: { from: string; to: string; certain: boolean }[] = [];
    const main = question.covers[0] ?? question.target;
    const spread = ["crash", "delete"].includes(question.kind);
    for (const [, steps] of groups) {
      let from = main;
      places.push(place(main, ""));
      for (const step of steps) {
        if (!step.id) continue;
        places.push(place(step.id, step.file));
        if (step.id === from) continue;
        links.push(spread || ["next", "trace"].includes(question.kind) ? { from, to: step.id, certain: true } : question.kind === "route" ? { from: question.id.slice(6), to: step.id, certain: true } : { from: step.id, to: main, certain: true });
        if (spread || question.kind === "trace") from = step.id;
      }
      if (question.kind === "route") places.push(place(question.id.slice(6), ""));
    }
    const tones: Painted["tones"] = new Map([[main, spread ? "target" : "now"]]);
    if (spread) for (const l of links) tones.set(l.to, "will");
    return { drawing: drawPlaces(places, links), painted: { tones, roads: new Map(links.map((l, i) => [`${l.from}>${l.to}`, { look: spread ? "break" : "strong", delay: 0.2 + 0.25 * i }])) } satisfies Painted };
  }, [groups, question]);
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2"><h3>Why</h3><FromCode /></div>
      {drawing.boxes.length > 1 && <Canvas drawing={drawing} painted={painted} label="The same explanation on the map" className="hidden h-60 border border-line md:block" />}
      {groups.map(([id, steps]) => <div key={id}>{groups.length > 1 && id && <p className="mb-1 font-mono text-sm font-semibold">{nameOf(id)}</p>}<Chain steps={steps} /></div>)}
    </div>
  );
}
