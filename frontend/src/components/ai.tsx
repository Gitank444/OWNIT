import { useState, type ReactNode } from "react";
import { messageOf, post, projectUrl, useData } from "../lib/api";
import { useProject } from "../lib/project";
import { Icon } from "./Icon";
import { Rich } from "./Rich";

export interface MentorStatus { on: boolean; provider: string; model: string; consent: boolean; used_tokens: number; limit_tokens: number }
export interface Claim { text: string; about: "repo" | "general"; places: { file: string; line: number }[] }
interface Explained {
  claims: Claim[]; removed: number; provider: string; model: string; tokens: number; cached: boolean;
  fallback?: { text: string; file: string; line: number };
}

export const AiTag = ({ children = "AI explanation" }: { children?: ReactNode }) => <span className="inline-flex items-center gap-1.5 rounded-full border-[1.5px] border-dotted border-ink bg-card px-2.5 text-tiny font-bold"><Icon name="speech" size={15} />{children}</span>;

/** Everything a model wrote stands in this frame. Computed facts never do. */
export function AiBox({ children, model, tokens, cached }: { children: ReactNode; model?: string; tokens?: number; cached?: boolean }) {
  return (
    <div className="rounded-[20px] rounded-bl-none border-[2.5px] border-dotted border-edge bg-quiet p-4">
      <p className="mb-2 flex flex-wrap items-baseline gap-x-3 text-small"><AiTag />
        <span>It can be wrong. It never changes your ownership.</span></p>
      {children}
      {model && <p className="mt-3 text-small">{model}, {cached ? "saved answer, no tokens used" : `${tokens?.toLocaleString("en")} tokens`}</p>}
    </div>
  );
}

export function Claims({ claims }: { claims: Claim[] }) {
  return (
    <ul className="space-y-2">
      {claims.map((c, i) => (
        <li key={i}><Rich text={c.text} />{c.places.map((p) => <code key={`${p.file}${p.line}`} className="ml-2 text-small">{p.file}:{p.line}</code>)}</li>
      ))}
    </ul>
  );
}

/** Ask before any code leaves this computer. */
export function Consent({ status, done }: { status: MentorStatus; done: () => void }) {
  const { summary } = useProject();
  const [error, setError] = useState("");
  const allow = () => post(projectUrl(summary.id, "/mentor/consent"), { given: true }).then(done, (e: unknown) => setError(messageOf(e)));
  return (
    <div className="rounded-[20px] rounded-bl-none border-[2.5px] border-dotted border-edge p-4">
      <h3>Send parts of this project to {status.provider}?</h3>
      <p className="mt-1 max-w-[65ch] text-small">For AI help, parts of your code and your own answers leave this computer. Secrets we find are hidden first. You pay the provider for the tokens. You can say no: everything else works without it.</p>
      <button className="btn btn-small mt-3" onClick={() => void allow()}>Allow for this project</button>
      {error && <p role="alert" className="mt-2 font-semibold text-fail">{error}</p>}
    </div>
  );
}

export function AskMentor({ node, name }: { node: string; name: string }) {
  const { summary } = useProject();
  const { data: status, reload } = useData<MentorStatus>(projectUrl(summary.id, "/mentor"));
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [answer, setAnswer] = useState<Explained | null>(null);
  if (!status?.on) return null;
  if (!status.consent) return <Consent status={status} done={reload} />;
  const ask = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true); setError("");
    try { setAnswer(await post<Explained>(projectUrl(summary.id, "/mentor/explain"), { node, question })); }
    catch (e) { setError(messageOf(e)); }
    setBusy(false);
  };
  return (
    <section aria-label="Ask the AI mentor">
      <form onSubmit={(e) => void ask(e)}>
        <label className="font-semibold" htmlFor="ask-mentor">Ask the AI mentor about {name}</label>
        <textarea id="ask-mentor" className="field mt-1 w-full" rows={2} maxLength={1000} value={question} placeholder="What does this do, and why is it needed?" onChange={(e) => setQuestion(e.target.value)} />
        <button className="btn btn-small mt-1" disabled={busy}>{busy ? "Reading the code…" : "Ask"}</button>
      </form>
      {error && <p role="alert" className="mt-2 font-semibold text-fail">{error}</p>}
      <div aria-live="polite" className="mt-3">
        {answer && answer.claims.length > 0 && (
          <AiBox model={answer.model} tokens={answer.tokens} cached={answer.cached}><Claims claims={answer.claims} />
            {answer.removed > 0 && <p className="mt-2 text-small">{answer.removed} {answer.removed === 1 ? "statement was" : "statements were"} removed because the code did not support {answer.removed === 1 ? "it" : "them"}.</p>}
          </AiBox>
        )}
        {answer?.fallback && <p className="note block!">The AI said nothing we could check. From your code: {answer.fallback.text} <code>{answer.fallback.file}:{answer.fallback.line}</code></p>}
      </div>
    </section>
  );
}
