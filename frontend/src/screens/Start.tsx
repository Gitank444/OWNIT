import { useEffect, useRef, useState, type FormEvent } from "react";
import { ThemeButton } from "../components/ThemeButton";
import { Problem } from "../components/ui";
import { get, messageOf, post, remove, useData, type Job, type SavedProject } from "../lib/api";
import { go, link } from "../lib/router";

const isLink = (text: string) => /^(https?:\/\/|www\.|github\.com\/|git@)/i.test(text.trim());

/** Follow a running analysis until it ends. */
export function useJob(onDone: (project: string) => void) {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  const done = useRef(onDone);
  useEffect(() => { done.current = onDone; });
  const running = job?.state === "running" ? job.id : null;
  useEffect(() => {
    if (!running) return;
    let stopped = false;
    const timer = window.setInterval(() => {
      get<Job>(`/api/jobs/${running}`).then((next) => {
        if (stopped) return;
        setJob(next);
        if (next.state === "done" && next.project) done.current(next.project);
        if (next.state === "failed") setError(next.error?.message ?? "The analysis failed.");
      }, (problem: unknown) => { if (!stopped) { setError(messageOf(problem)); setJob(null); } });
    }, 250);
    return () => { stopped = true; window.clearInterval(timer); };
  }, [running]);
  const start = (url: string, body?: unknown) => {
    setError(null);
    post<Job>(url, body).then(setJob, (problem: unknown) => setError(messageOf(problem)));
  };
  return { job: running ? job : null, error, start };
}

export function JobProgress({ job }: { job: Job }) {
  const share = job.total > 0 ? Math.round((100 * job.done) / job.total) : null;
  return (
    <div role="status" className="border-l-4 border-water bg-sheet p-4">
      <p className="font-semibold">{job.step}{job.total > 0 && ` (${job.done} of ${job.total})`}</p>
      <div className="mt-2 h-2 border border-ink">
        <div className={`h-full bg-water ${share === null ? "w-1/3 animate-pulse" : ""}`} style={share === null ? undefined : { width: `${share}%` }} />
      </div>
      <p className="mt-2 text-sm text-pencil">OwnIt only reads the code. It never runs it.</p>
    </div>
  );
}

/** A small drawing of the idea: the same land, more and more filled in. */
function SheetArt() {
  const plots = [[10, 14, 84, 40, 3], [106, 14, 60, 40, 2], [178, 14, 100, 40, 0], [10, 66, 60, 56, 1], [82, 66, 110, 56, 3], [204, 66, 74, 56, 0], [10, 134, 124, 40, 2], [146, 134, 60, 40, 0], [218, 134, 60, 40, 0]] as const;
  return (
    <svg viewBox="0 0 288 188" className="w-full" aria-hidden>
      <defs><pattern id="hatch" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="7" height="7" fill="var(--sheet)" /><rect width="2.6" height="7" fill="var(--ochre-soft)" /></pattern></defs>
      <path d="M94 34h12M166 34h12M52 54v12M137 54v12M72 94h10M192 94h12M72 122v12M176 122v12M134 154h12M206 154h12" stroke="var(--pencil)" fill="none" />
      {plots.map(([x, y, w, h, s], i) => (
        <rect key={i} x={x} y={y} width={w} height={h} fill={["transparent", "var(--sheet)", "url(#hatch)", "var(--land-soft)"][s]}
          stroke={["var(--pencil)", "var(--pencil)", "var(--ochre)", "var(--land)"][s]} strokeWidth={[0.8, 1, 1.6, 2.6][s]} />
      ))}
    </svg>
  );
}

export function Start() {
  const [source, setSource] = useState("");
  const saved = useData<SavedProject[]>("/api/projects");
  const { job, error, start } = useJob((project) => go(link(project, "map")));
  const busy = job !== null;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (source.trim()) start("/api/projects", { kind: isLink(source) ? "github" : "folder", source });
  };
  return (
    <div className="mx-auto max-w-5xl px-5 py-6">
      <div className="flex items-center justify-between"><span className="font-head text-xl font-bold">OwnIt</span><ThemeButton /></div>
      <main className="mt-10 grid gap-10 md:grid-cols-[1.35fr_1fr]">
        <div>
          <h1 className="text-4xl! md:text-5xl!">Can you defend the code in your own project?</h1>
          <p className="mt-4 max-w-[58ch] text-lg">Open a Python project. OwnIt draws it as a map, asks you what breaks and why, and checks your answers against the code itself.</p>
          <form onSubmit={submit} className="mt-8">
            <label htmlFor="source" className="font-semibold">GitHub link or folder on this computer</label>
            <div className="mt-1.5 flex flex-wrap gap-2">
              <input id="source" className="field min-w-60 flex-1" value={source} onChange={(e) => setSource(e.target.value)} disabled={busy}
                placeholder="https://github.com/you/project" autoComplete="off" spellCheck={false} aria-describedby="source-help" />
              <button className="btn btn-main" disabled={busy || !source.trim()}>Draw my map</button>
            </div>
            <p id="source-help" className="mt-1.5 text-sm text-pencil">Public repositories only. For a folder, paste its full path, like C:\Users\you\project.</p>
          </form>
          <div className="mt-5 flex flex-wrap items-center gap-3">
            <button className="btn" disabled={busy} onClick={() => start("/api/projects", { kind: "demo" })}>Try the demo project</button>
            <span className="text-sm text-pencil">A small FastAPI app that answers questions about a campus, with RAG and LangGraph.</span>
          </div>
          <div className="mt-6">{job ? <JobProgress job={job} /> : error && <Problem text={error} />}</div>
        </div>
        <div className="space-y-6">
          <figure className="sheet p-4"><SheetArt /><figcaption className="mt-3 text-sm text-pencil">Your code starts as a pencil outline. Each correct answer inks a piece. Nothing else does.</figcaption></figure>
          {saved.error && <Problem text={saved.error} retry={saved.reload} />}
          {saved.data && saved.data.length > 0 && (
            <section aria-labelledby="saved">
              <h2 id="saved">Your maps</h2>
              <ul className="mt-2 divide-y divide-line border-y border-line">
                {saved.data.map((p) => <SavedRow key={p.id} project={p} changed={saved.reload} />)}
              </ul>
              <p className="mt-3 text-sm"><a href="#/traces">AI calls on this computer</a></p>
            </section>
          )}
        </div>
      </main>
    </div>
  );
}

function SavedRow({ project, changed }: { project: SavedProject; changed: () => void }) {
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState("");
  return (
    <li className="py-2">
      <div className="flex items-center justify-between gap-3">
        <a href={link(project.id, "map")} className="min-w-0 font-semibold"><span className="block truncate">{project.name}</span></a>
        {!asking && <button className="btn btn-quiet btn-small" onClick={() => setAsking(true)} aria-label={`Remove ${project.name}`}>Remove</button>}
      </div>
      <p className="truncate text-sm text-pencil">{project.source === "demo" ? "Comes with OwnIt" : project.source}</p>
      {asking && (
        <div className="mt-2 flex flex-wrap items-center gap-2 text-sm">
          <span>This deletes the map and all your answers.</span>
          <button className="btn btn-small" onClick={() => remove(`/api/projects/${project.id}`).then(changed, (e: unknown) => setError(messageOf(e)))}>Delete</button>
          <button className="btn btn-quiet btn-small" onClick={() => setAsking(false)}>Keep it</button>
        </div>
      )}
      {error && <p role="alert" className="text-sm text-flare">{error}</p>}
    </li>
  );
}
