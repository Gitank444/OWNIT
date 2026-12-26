import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { AtlasPicture } from "../components/Atlas";
import { ThemeButton } from "../components/ThemeButton";
import { Problem } from "../components/ui";
import { get, messageOf, post, projectUrl, remove, useData, type Job, type MapData, type SavedProject } from "../lib/api";
import { chart } from "../lib/atlas";
import demo from "../lib/demo.json";
import { ProjectMap } from "../lib/mapModel";
import { go, link } from "../lib/router";
import { isPublic } from "../lib/site";

const isLink = (text: string) => /^(https?:\/\/|www\.|github\.com\/|git@)/i.test(text.trim());
const PLAIN = { opened: [], tests: false, services: false };

/** Follow a running analysis until it ends. */
export function useJob(onDone: (project: string) => void) {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [stopping, setStopping] = useState(false);
  const done = useRef(onDone);
  useEffect(() => { done.current = onDone; });
  // Every answer goes through here: a quick analysis can already be over in the first one.
  const take = useCallback((next: Job) => {
    setJob(next);
    if (next.state === "done" && next.project) done.current(next.project);
    if (next.state === "failed" && next.error?.code !== "cancelled") setError(next.error?.message ?? "The analysis failed.");
  }, []);
  const running = job?.state === "running" ? job.id : null;
  useEffect(() => {
    if (!running) return;
    let stopped = false;
    const timer = window.setInterval(() => {
      get<Job>(`/api/jobs/${running}`).then((next) => {
        if (!stopped) take(next);
      }, (problem: unknown) => { if (!stopped) { setError(messageOf(problem)); setJob(null); } });
    }, isPublic() ? 1000 : 250);
    return () => { stopped = true; window.clearInterval(timer); };
  }, [running, take]);
  const start = (url: string, body?: unknown) => {
    setError(null);
    setStopping(false);
    post<Job>(url, body).then(take, (problem: unknown) => setError(messageOf(problem)));
  };
  const cancel = () => {
    if (!running) return;
    setStopping(true);
    post(`/api/jobs/${running}/cancel`).catch((problem: unknown) => { setStopping(false); setError(messageOf(problem)); });
  };
  return { job: running ? job : null, error, start, cancel, stopping };
}

export function JobProgress({ job, cancel, stopping }: { job: Job; cancel: () => void; stopping: boolean }) {
  const share = job.total > 0 ? Math.round((100 * job.done) / job.total) : null;
  return (
    <div className="panel p-4">
      <div className="flex items-start justify-between gap-3">
        <p role="status" className="font-head text-lead font-bold">{stopping ? "Stopping" : <>{job.step}{job.total > 0 && ` (${job.done} of ${job.total})`}</>}</p>
        <button type="button" className="btn btn-small" disabled={stopping} onClick={cancel}>Cancel</button>
      </div>
      <div className="mt-2.5 h-3 overflow-hidden rounded-[4px] bg-quiet">
        <div className={`h-full bg-ink transition-[width] ${share === null ? "w-1/3 animate-pulse" : ""}`} style={share === null ? undefined : { width: `${share}%` }} />
      </div>
      <p className="mt-2 text-small text-muted">OwnIt only reads the code. It never runs it.</p>
    </div>
  );
}

export function Start() {
  const [source, setSource] = useState("");
  const saved = useData<SavedProject[]>("/api/projects");
  const { job, error, start, cancel, stopping } = useJob((project) => go(link(project, "map")));
  const busy = job !== null, shared = isPublic();
  const hero = useMemo(() => {
    const map = new ProjectMap(demo as MapData);
    return chart(map, { ...PLAIN, need: map.files.filter((f) => !map.hollow(f)).map((f) => f.id) }, { width: 640, height: 600 });
  }, []);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (source.trim()) start("/api/projects", { kind: shared || isLink(source) ? "github" : "folder", source });
  };
  return (
    <div className="min-h-screen bg-sea">
      <div className="mx-auto flex max-w-7xl items-center justify-between px-5 py-4 lg:px-8"><span className="font-head text-title font-extrabold">OwnIt</span><ThemeButton /></div>
      <main className="mx-auto max-w-7xl px-5 pb-14 lg:px-8">
        <div className="grid items-center gap-8 *:min-w-0 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)] lg:gap-10">
          <div>
            <h1 className="text-hero! font-extrabold!">Own the code in your project.</h1>
            <p className="mt-4 max-w-[46ch] text-lead">OwnIt draws your Python project as a map and asks you what breaks and why. Each piece you can explain becomes yours, in full colour.</p>
            <div className="panel mt-7 p-5">
              <form onSubmit={submit}>
                <label htmlFor="source" className="font-semibold">{shared ? "Link to a public GitHub project" : "GitHub link or folder on this computer"}</label>
                <div className="mt-1.5 flex flex-wrap gap-2">
                  <input id="source" className="field w-auto! min-w-52 flex-1" value={source} onChange={(e) => setSource(e.target.value)} disabled={busy}
                    placeholder="https://github.com/you/project" autoComplete="off" spellCheck={false} aria-describedby="source-help" />
                  <button className={`btn min-h-11! max-sm:w-full ${source.trim() ? "btn-go" : ""}`} disabled={busy || !source.trim()}>Draw my map</button>
                </div>
                <p id="source-help" className="mt-1.5 text-small text-muted">{shared ? "Python projects only. A larger one can take a few minutes."
                  : <>A public repository, or the full path of a folder, like <span className="whitespace-nowrap">C:\Users\you\project</span>.</>}</p>
              </form>
              <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-rule pt-4">
                <button className={`btn min-h-11! max-sm:w-full ${source.trim() ? "" : "btn-go"}`} disabled={busy} onClick={() => start("/api/projects", { kind: "demo" })}>Try the demo project</button>
                <span className="min-w-52 flex-1 text-small text-muted">A small app that answers questions about a campus. This is its map.</span>
              </div>
            </div>
            {shared && <p className="mt-3 max-w-[60ch] text-small">Your maps and answers belong to this browser. A cookie remembers you, and there is no account. This is a small free website, so your progress can be deleted at any time.</p>}
            {(job || error) && <div className="mt-4">{job ? <JobProgress job={job} cancel={cancel} stopping={stopping} /> : <Problem text={error!} />}</div>}
          </div>
          <div className="max-lg:-mx-5 max-sm:h-80 max-sm:overflow-hidden" style={{ aspectRatio: "1.07" }}><AtlasPicture sheet={hero.atlas} ink labels /></div>
        </div>
        {saved.error && <div className="mt-10"><Problem text={saved.error} retry={saved.reload} /></div>}
        {saved.data && saved.data.length > 0 && <Saved projects={saved.data} changed={saved.reload} />}
      </main>
    </div>
  );
}

const PICTURES = 6;

function Saved({ projects, changed }: { projects: SavedProject[]; changed: () => void }) {
  // One map after the other: a project that was not open for a while has to be read again.
  const [ready, setReady] = useState(0);
  return (
    <section aria-labelledby="saved" className="mt-14">
      <div className="flex flex-wrap items-baseline justify-between gap-3"><h2 id="saved" className="text-title!">Your maps</h2>{!isPublic() && <a className="text-small font-semibold" href="#/traces">AI calls on this computer</a>}</div>
      <ul className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {projects.map((p, i) => <SavedCard key={p.id} project={p} draw={i <= ready && i < PICTURES} drawn={() => setReady((r) => Math.max(r, i + 1))} changed={changed} />)}
      </ul>
    </section>
  );
}

function SavedCard({ project, draw, drawn, changed }: { project: SavedProject; draw: boolean; drawn: () => void; changed: () => void }) {
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState("");
  const { data, error: missing } = useData<MapData>(draw ? projectUrl(project.id, "/map") : null);
  const settled = Boolean(data ?? missing);
  useEffect(() => { if (settled) drawn(); });
  const map = useMemo(() => (data ? new ProjectMap(data) : null), [data]);
  const picture = useMemo(() => (map && map.files.length > 0 ? chart(map, PLAIN, { width: 1150, height: 540 }) : null), [map]);
  const core = map?.lands.reduce((n, l) => n + l.core, 0) ?? 0, owned = map?.lands.reduce((n, l) => n + l.owned, 0) ?? 0;
  return (
    <li className="panel flex flex-col overflow-hidden">
      <a href={link(project.id, "map")} className="group block no-underline" aria-label={project.name}>
        <div className="h-40 overflow-hidden border-b border-rule bg-sea">{picture && <AtlasPicture sheet={picture.atlas} />}</div>
        <span className="block truncate px-4 pt-3 font-head text-lead font-bold group-hover:underline">{project.name}</span>
      </a>
      <div className="flex items-center justify-between gap-3 px-4 pb-3">
        <p className="min-w-0 text-small text-muted"><span className="block truncate" title={project.source}>{project.source === "demo" ? "Comes with OwnIt" : project.source}</span>
          <span className="block">{!map ? " " : core === 0 ? "No score, too little code" : `${owned} of ${core} core functions owned`}</span></p>
        {!asking && <button className="btn btn-quiet btn-small" onClick={() => setAsking(true)} aria-label={`Remove ${project.name}`}>Remove</button>}
      </div>
      {asking && (
        <div className="flex flex-wrap items-center gap-2 border-t border-rule px-4 py-3 text-small">
          <span className="w-full">This deletes the map and all your answers.</span>
          <button className="btn btn-small" onClick={() => remove(`/api/projects/${project.id}`).then(changed, (e: unknown) => setError(messageOf(e)))}>Delete</button>
          <button className="btn btn-quiet btn-small" onClick={() => setAsking(false)}>Keep it</button>
        </div>
      )}
      {error && <p role="alert" className="px-4 pb-3 text-small font-semibold text-fail">{error}</p>}
    </li>
  );
}
