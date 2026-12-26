import { useState } from "react";
import { AiBox, AiTag, Claims, Consent, type Claim, type MentorStatus } from "../components/ai";
import { Icon, type IconName } from "../components/Icon";
import { Rich } from "../components/Rich";
import { FromCode, Loading, Problem, Title } from "../components/ui";
import { messageOf, post, projectUrl, useData } from "../lib/api";
import { useProject } from "../lib/project";
import { link } from "../lib/router";
import { isPublic } from "../lib/site";

type Met = "yes" | "partly" | "no";
interface Point { text: string; source: "code" | "concept"; file: string; line: number }
interface Turn {
  kind: string; question: string; concept: string; answer?: string; rubric?: Point[]; weak?: string; score?: number; graded_by?: "ai" | "self";
  checked?: boolean[]; corrected?: boolean; follow_up?: string; follow_up_answer?: string; ai_error?: string;
  ai?: { marks: { met: Met; quote: string }[]; strong: string; missing: string; better: Claim[]; score: number; model: string; tokens: number; cached: boolean };
}
interface Interview { id: number; mode: "self" | "ai"; created: number; finished: number | null; turns: Turn[] }
interface Data { interviews: Interview[]; mentor: MentorStatus }

const KINDS: Record<string, string> = { overview: "Overview", flow: "Request flow", decision: "Decision", failure: "Failure case", change: "Change", improve: "Improvement" };
const percent = (turns: Turn[]) => Math.round((100 * turns.reduce((sum, t) => sum + (t.score ?? 0), 0)) / Math.max(1, turns.length));

export function InterviewScreen() {
  const { summary } = useProject();
  const { data, error, reload } = useData<Data>(projectUrl(summary.id, "/interviews"));
  const [current, setCurrent] = useState<Interview | null>(null);
  if (error) return <div className="p-6"><Problem text={error} retry={reload} /></div>;
  if (!data) return <Loading />;
  if (current) return <Running interview={current} update={setCurrent} leave={() => { setCurrent(null); reload(); }} />;
  return <Lobby data={data} open={setCurrent} reload={reload} />;
}

function Lobby({ data, open, reload }: { data: Data; open: (i: Interview) => void; reload: () => void }) {
  const { summary } = useProject();
  const [error, setError] = useState("");
  const { mentor, interviews } = data;
  const unfinished = interviews.find((i) => !i.finished);
  const start = (mode: "self" | "ai") => post<Interview>(projectUrl(summary.id, "/interviews"), { mode }).then(open, (e: unknown) => setError(messageOf(e)));
  return (
    <div className="min-h-full bg-sea px-4 py-8 md:py-14">
    <div className="panel mx-auto max-w-2xl space-y-7 p-5 md:p-9">
      <Title sub="About eight questions on your own project, in the order a real interview often takes.">Mock interview</Title>
      <ol aria-label="Stages" className="flex flex-wrap gap-x-2 gap-y-2.5 text-small font-semibold">
        {Object.values(KINDS).map((k, i) => <li key={k} className="flex items-center gap-2">{i > 0 && <Icon name="next" size={15} />}<span className="rounded-full border-[1.5px] border-ink px-3 py-0.5">{k}</span></li>)}
      </ol>
      <ol className="grid gap-3 sm:grid-cols-3">
        {["Answer out loud, like in a real interview.", "Write down the main points of what you said.", "Compare them with a strong answer."].map((t, i) => (
          <li key={t} className="rounded-panel bg-quiet p-4"><span aria-hidden className="mb-2 grid h-7 w-7 place-items-center rounded-full bg-ink text-small font-bold text-card">{i + 1}</span>{t}</li>
        ))}
      </ol>
      {error && <Problem text={error} />}
      <div className="flex flex-wrap gap-3">
        {unfinished && <button className="btn btn-go" onClick={() => open(unfinished)}>Continue your interview</button>}
        <button className={`btn ${unfinished ? "" : "btn-go"}`} onClick={() => void start("self")}>{unfinished ? "Start a new one" : "Start the interview"}</button>
        {mentor.on && mentor.consent && <button className="btn" onClick={() => void start("ai")}>Start with AI feedback</button>}
      </div>
      {mentor.on ? !mentor.consent && <Consent status={mentor} done={reload} />
        : <p className="text-small text-muted">{isPublic() ? "This website has no AI feedback." : "AI feedback is off, because no AI key is set."} You check your answers yourself, with points from your code. That works fully.</p>}
      {interviews.some((i) => i.finished) && (
        <section><h2>Earlier interviews</h2>
          <ul className="mt-2 divide-y divide-rule border-y border-rule">
            {interviews.filter((i) => i.finished).map((i) => (
              <li key={i.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <span>{new Date(i.created * 1000).toLocaleString("en", { dateStyle: "medium", timeStyle: "short" })}</span>
                <span>{percent(i.turns)}% <span className="text-muted">{i.mode === "ai" ? "AI advice" : "self-assessed"}</span></span>
                <button className="btn btn-small" onClick={() => open(i)}>Look at it</button>
              </li>
            ))}
          </ul>
        </section>
      )}
      {!isPublic() && <ExportChoice />}
    </div>
    </div>
  );
}

function ExportChoice() {
  const { data, reload } = useData<{ export: boolean }>("/api/settings");
  if (!data) return null;
  const change = (given: boolean) => post("/api/settings", { given }).then(reload, reload);
  return (
    <details className="border-t border-rule pt-3 text-small"><summary className="cursor-pointer font-semibold">Export your interview data</summary>
      <p className="mt-2 max-w-[65ch]">Off by default. The file holds questions, the points of a strong answer, your answers, the marks and your corrections, for all projects. It holds no code and no project names of its own, and secrets we find are hidden. The names of your functions can appear in questions and answers. Nothing is sent anywhere: you only save a file.</p>
      <label className="mt-2 flex items-center gap-2"><input type="checkbox" checked={data.export} onChange={(e) => void change(e.target.checked)} />Allow the export</label>
      {data.export && <a className="btn btn-small mt-2" href="/api/export.jsonl" download="ownit-interviews.jsonl">Save as JSONL</a>}
    </details>
  );
}

function Running({ interview, update, leave }: { interview: Interview; update: (i: Interview) => void; leave: () => void }) {
  const open = interview.turns.findIndex((t) => t.score === undefined);
  const [at, setAt] = useState(open === -1 ? interview.turns.length : open);
  const turn = interview.turns[at];
  return (
    <div className="mx-auto max-w-2xl px-4 py-5 md:py-9">
      <nav aria-label="Questions" className="mb-9 flex flex-wrap items-center gap-1.5">
        {interview.turns.map((t, i) => (
          <button key={i} onClick={() => setAt(i)} aria-current={i === at ? "step" : undefined} aria-label={`Question ${i + 1}${t.score === undefined ? "" : ", answered"}`}
            className={`h-8 w-8 rounded-full border-2 text-small font-semibold aria-[current=step]:border-ink aria-[current=step]:border-solid aria-[current=step]:outline-2 aria-[current=step]:outline-offset-2 aria-[current=step]:outline-ink ${t.score === undefined ? "border-dashed border-edge" : "border-ink bg-ink text-card"}`}>{i + 1}</button>
        ))}
        <button className="btn btn-quiet btn-small ml-auto" onClick={leave}>Leave, keep my answers</button>
      </nav>
      {turn ? <Question key={at} interview={interview} index={at} turn={turn} update={update} next={() => setAt(at + 1)} />
        : <Summary interview={interview} show={setAt} leave={leave} />}
    </div>
  );
}

function Question({ interview, index, turn, update, next }: { interview: Interview; index: number; turn: Turn; update: (i: Interview) => void; next: () => void }) {
  const { summary } = useProject();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [correcting, setCorrecting] = useState(false);
  const send = async (path: "answer" | "check", body: object) => {
    setBusy(true); setError("");
    try { update(await post<Interview>(projectUrl(summary.id, `/interviews/${interview.id}/${path}`), { turn: index, ...body })); setCorrecting(false); }
    catch (e) { setError(messageOf(e)); }
    setBusy(false);
  };
  const ai = interview.mode === "ai";
  const followUp = turn.follow_up && turn.follow_up_answer === undefined && !turn.corrected;
  const checking = turn.answer !== undefined && (correcting || turn.score === undefined);
  return (
    <div className="space-y-6">
      <div><p className="mb-2 text-small font-semibold text-muted">Question {index + 1} of {interview.turns.length}, {(KINDS[turn.kind] ?? turn.kind).toLowerCase()}</p>
        <Title><Rich text={turn.question} /></Title></div>
      {error && <Problem text={error} />}
      {turn.answer === undefined ? <AnswerForm label="Your answer" busy={busy} button={ai ? "Get AI feedback" : "Show me what a strong answer contains"} send={(answer) => void send("answer", { answer })} /> : (
        <>
          <section><h2>Your answer</h2><p className="mt-1 whitespace-pre-wrap rounded-box bg-quiet p-3.5">{turn.answer || "You skipped this one."}</p>
            {turn.follow_up_answer && <><p className="mt-3 text-small text-muted">Follow-up: {turn.follow_up}</p><p className="mt-1 whitespace-pre-wrap rounded-box bg-quiet p-3.5">{turn.follow_up_answer}</p></>}</section>
          {turn.ai_error && <p role="status" className="note block!">{turn.ai_error} Your answer is saved. You can check the points yourself.</p>}
          {checking ? <Checklist turn={turn} busy={busy} save={(met) => void send("check", { met })} /> : <Marked turn={turn} />}
          {turn.ai && !checking && (
            <AiBox model={turn.ai.model} tokens={turn.ai.tokens} cached={turn.ai.cached}>
              <div className="space-y-3">
                {turn.ai.strong && <p><strong>Good:</strong> <Rich text={turn.ai.strong} /></p>}
                {turn.ai.missing && <p><strong>Missing:</strong> <Rich text={turn.ai.missing} /></p>}
                {turn.ai.better.length > 0 && <div><p className="font-semibold">A better answer</p><Claims claims={turn.ai.better} /></div>}
              </div>
            </AiBox>
          )}
          {turn.ai && !checking && !turn.corrected && <button className="btn btn-small" onClick={() => setCorrecting(true)}>I do not agree with these marks</button>}
          {followUp && !checking && <section className="border-t border-rule pt-4"><h2><Rich text={turn.follow_up!} /></h2><p className="mb-2 text-small text-muted">Follow-up question from the AI. You can also go on.</p><AnswerForm label="Your answer to the follow-up" busy={busy} button="Send" send={(answer) => void send("answer", { answer })} /></section>}
          {turn.score !== undefined && !checking && (
            <div className="flex flex-wrap gap-2"><button className={`btn ${followUp ? "" : "btn-go"}`} onClick={next}>{index + 1 === interview.turns.length ? "See the result" : "Next question"}</button>
              {turn.concept && <a className="btn" href={link(summary.id, "learn", { concept: turn.concept })}>Read the lesson</a>}</div>
          )}
        </>
      )}
    </div>
  );
}

function AnswerForm({ label, button, busy, send }: { label: string; button: string; busy: boolean; send: (text: string) => void }) {
  const [text, setText] = useState("");
  return (
    <form onSubmit={(e) => { e.preventDefault(); send(text); }}>
      <label className="font-semibold" htmlFor="spoken">{label}</label>
      <textarea id="spoken" className="field mt-1 w-full" rows={7} maxLength={8000} value={text} onChange={(e) => setText(e.target.value)} placeholder="The main points are enough. Use simple words." />
      <div className="mt-2 flex flex-wrap gap-2"><button className="btn btn-go" disabled={busy || !text.trim()}>{busy ? "Please wait…" : button}</button>
        <button type="button" className="btn btn-quiet" disabled={busy} onClick={() => send("")}>I do not know, show me</button></div>
    </form>
  );
}

const Source = ({ point }: { point: Point }) => (point.source === "code" ? <FromCode file={point.file} line={point.line} /> : <span className="text-small text-muted">General knowledge</span>);

function Checklist({ turn, busy, save }: { turn: Turn; busy: boolean; save: (met: boolean[]) => void }) {
  const points = turn.rubric ?? [];
  const [met, setMet] = useState(() => points.map((_, i) => turn.checked?.[i] ?? turn.ai?.marks[i]?.met === "yes"));
  return (
    <fieldset className="panel p-5"><legend className="px-1 font-head text-[1.25rem] font-bold">What did your answer contain?</legend>
      <p className="mb-3 text-small text-muted">Tick only what you really said. This is your own assessment.</p>
      <ul className="space-y-3">{points.map((p, i) => (
        <li key={i}><label className="flex cursor-pointer gap-3"><input type="checkbox" className="mt-1 h-5 w-5 flex-none accent-(--ink)" checked={met[i]} onChange={(e) => setMet(met.map((m, j) => (j === i ? e.target.checked : m)))} />
          <span><span className="block"><Rich text={p.text} /></span><Source point={p} /></span></label></li>))}</ul>
      {turn.weak && <p className="mt-4 border-t border-rule pt-3 text-small"><strong>A weak answer sounds like this:</strong> <Rich text={turn.weak} /></p>}
      <button className="btn btn-go mt-4" disabled={busy} onClick={() => save(met)}>Save my marks</button>
    </fieldset>
  );
}

function Marked({ turn }: { turn: Turn }) {
  const self = turn.graded_by === "self";
  const mark = (i: number): Met => (self ? (turn.checked?.[i] ? "yes" : "no") : (turn.ai?.marks[i]?.met ?? "no"));
  const words: Record<Met, string> = { yes: "Said", partly: "Partly", no: "Missing" };
  return (
    <section><h2>What a strong answer contains</h2>
      <p className="text-small text-muted">{self ? "Self-assessed" : <AiTag>AI marks, only advice</AiTag>}: {Math.round(100 * (turn.score ?? 0))}%{turn.corrected && ". You corrected the AI."}</p>
      <ul className="mt-2 divide-y divide-rule border-y border-rule">{turn.rubric?.map((p, i) => (
        <li key={i} className="grid grid-cols-[5.8rem_1fr] gap-3 py-2"><span className="flex items-center gap-1.5 self-start font-bold"><Icon name={({ yes: "check", partly: "maybe", no: "minus" } as const)[mark(i)]} size={16} weight={3} />{words[mark(i)]}</span>
          <span><span className="block"><Rich text={p.text} /></span><Source point={p} />{!self && turn.ai?.marks[i]?.quote && <span className="block text-small">You said: “{turn.ai.marks[i].quote}”</span>}</span></li>))}</ul>
    </section>
  );
}

function Summary({ interview, show, leave }: { interview: Interview; show: (i: number) => void; leave: () => void }) {
  const { summary } = useProject();
  const { turns } = interview;
  const open = turns.filter((t) => t.score === undefined).length;
  const weakest = [...turns].filter((t) => t.concept && (t.score ?? 0) < 0.6).sort((a, b) => (a.score ?? 0) - (b.score ?? 0))[0];
  const list = (title: string, at: number[], icon: IconName, none: string) => (
    <section><h2 className="flex items-center gap-2"><Icon name={icon} weight={2.6} />{title}</h2>
      {at.length === 0 ? <p className="mt-1 text-muted">{none}</p> : <ul className="mt-2 divide-y divide-rule border-y border-rule">{at.map((i) => (
        <li key={i} className="grid grid-cols-[3.2rem_1fr] items-baseline gap-3 py-2.5"><span className="font-bold tabular-nums">{turns[i]!.score === undefined ? "open" : `${Math.round(100 * turns[i]!.score!)}%`}</span><button className="text-left font-semibold underline-offset-3 hover:underline" onClick={() => show(i)}><Rich text={turns[i]!.question} /></button></li>))}</ul>}
    </section>
  );
  return (
    <div className="space-y-6">
      <Title sub={open ? `${open} questions are still open.` : `${interview.mode === "ai" ? "AI advice" : "Self-assessed"}. This is separate from ownership and never changes it.`}>{open ? "Not finished yet" : `Interview readiness: ${percent(turns)}%`}</Title>
      {list("Strengths", turns.flatMap((t, i) => (t.score !== undefined && t.score >= 0.6 ? [i] : [])), "check", "No answer had most of its points yet. That is what practice is for.")}
      {list("Gaps", turns.flatMap((t, i) => (t.score !== undefined && t.score < 0.6 ? [i] : [])), "flag", "No big gap. Try it again in a few days.")}
      {open > 0 && list("Still open", turns.flatMap((t, i) => (t.score === undefined ? [i] : [])), "maybe", "")}
      <div className="flex flex-wrap gap-2">
        {weakest ? <a className="btn btn-go" href={link(summary.id, "learn", { concept: weakest.concept })}>Read the lesson for your weakest answer</a> : <a className="btn btn-go" href={link(summary.id, "report")}>See your report</a>}
        <button className="btn" onClick={leave}>Back to interviews</button>
      </div>
    </div>
  );
}
