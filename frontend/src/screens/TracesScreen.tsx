import type { MentorStatus } from "../components/ai";
import { ThemeButton } from "../components/ThemeButton";
import { Loading, Problem, Title } from "../components/ui";
import { useData } from "../lib/api";

interface Trace {
  id: number; purpose: string; created: number; model: string; tools: { name: string; input: Record<string, string>; error: boolean }[];
  problems: string[][]; retried: boolean; input_tokens: number; output_tokens: number; cached: boolean; result: string; seconds: number;
}

export function TracesScreen() {
  const { data, error, reload } = useData<{ mentor: MentorStatus; traces: Trace[] }>("/api/traces");
  return (
    <main className="mx-auto max-w-5xl p-4 md:p-6">
      <div className="mb-6 flex items-center justify-between"><a href="#/" className="font-head text-xl font-bold text-ink no-underline">OwnIt</a><ThemeButton /></div>
      <Title sub="Each time the AI mentor was used on this computer: what it looked up, what our check removed, and what it cost.">AI calls</Title>
      {error && <Problem text={error} retry={reload} />}
      {!data && !error && <Loading />}
      {data && <p className="mb-4">{data.mentor.on ? `${data.mentor.provider}, ${data.mentor.model}. ${data.mentor.used_tokens.toLocaleString("en")} of ${data.mentor.limit_tokens.toLocaleString("en")} tokens used since the start.` : "The AI mentor is off."}</p>}
      {data?.traces.length === 0 && <div className="border-l-4 border-water bg-sheet p-4"><p>No AI calls yet.</p><a className="btn btn-small mt-3" href="#/">Back to your projects</a></div>}
      <ul className="space-y-3">
        {data?.traces.map((t) => (
          <li key={t.id} className="sheet p-4">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4"><h2 className="text-lg!">{t.purpose === "grade" ? "Interview feedback" : "Explanation"}</h2><span className="text-sm text-pencil">{new Date(t.created * 1000).toLocaleString("en")}</span></div>
            <p className="text-sm">{t.model}, {t.cached ? "saved answer" : `${t.input_tokens.toLocaleString("en")} tokens in, ${t.output_tokens.toLocaleString("en")} out`}, {t.seconds.toFixed(1)} s, result: {t.result}{t.retried && ", asked twice"}</p>
            {t.tools.length > 0 && <p className="mt-2 text-sm">Looked up: {t.tools.map((tool, i) => <code key={i} className="mr-2">{tool.name}({Object.values(tool.input).join(", ")}){tool.error && " failed"}</code>)}</p>}
            {t.problems.flat().length > 0 ? <ul className="mt-2 list-disc pl-5 text-sm">{t.problems.flat().map((p, i) => <li key={i}>{p}</li>)}</ul> : t.result === "ok" && !t.cached && <p className="mt-1 text-sm text-pencil">Our check found nothing wrong.</p>}
          </li>
        ))}
      </ul>
    </main>
  );
}
