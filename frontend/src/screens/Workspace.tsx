import { useCallback, useEffect, useMemo, useState } from "react";
import { Icon, type IconName } from "../components/Icon";
import { ThemeButton } from "../components/ThemeButton";
import { Empty, Loading, Meter, Problem } from "../components/ui";
import { projectUrl, useData, type MapData, type Summary } from "../lib/api";
import { ProjectMap } from "../lib/mapModel";
import { Project } from "../lib/project";
import { link, type Route } from "../lib/router";
import { BreakScreen } from "./BreakScreen";
import { FlowScreen } from "./FlowScreen";
import { InterviewScreen } from "./InterviewScreen";
import { LearnScreen } from "./LearnScreen";
import { MapScreen } from "./MapScreen";
import { PracticeScreen } from "./PracticeScreen";
import { ReportScreen } from "./ReportScreen";

const SCREENS: { id: string; name: string; short?: string; icon: IconName; show: (route: Route) => React.ReactNode }[] = [
  { id: "map", name: "Map", icon: "map", show: (r) => <MapScreen params={r.params} /> },
  { id: "flow", name: "Watch a request", short: "Watch", icon: "watch", show: (r) => <FlowScreen params={r.params} /> },
  { id: "break", name: "Break it", icon: "break", show: (r) => <BreakScreen params={r.params} /> },
  { id: "practice", name: "Practice", icon: "practice", show: (r) => <PracticeScreen key={r.params.toString()} params={r.params} /> },
  { id: "learn", name: "Learn", icon: "learn", show: (r) => <LearnScreen params={r.params} /> },
  { id: "interview", name: "Interview", icon: "interview", show: () => <InterviewScreen /> },
  { id: "report", name: "Report", icon: "report", show: () => <ReportScreen /> },
];

export function Workspace({ id, route }: { id: string; route: Route }) {
  const { data: summary, error, reload: again } = useData<Summary>(projectUrl(id));
  const { data: nodes, error: mapError, reload: mapAgain } = useData<MapData>(projectUrl(id, "/map"));
  const reload = useCallback(() => { again(); mapAgain(); }, [again, mapAgain]);
  const map = useMemo(() => (nodes ? new ProjectMap(nodes) : null), [nodes]);
  const context = useMemo(() => (summary && map ? { summary, map, reload } : null), [summary, map, reload]);
  if (!context) {
    const problem = error ?? mapError;
    return (
      <main className="grid min-h-screen place-items-center bg-sea p-6"><div className="panel w-full max-w-xl p-6">
        {problem ? <Problem text={problem} retry={reload}><a className="btn btn-small" href="#/">Back to start</a></Problem> : <Loading text="Opening your map" />}
      </div></main>
    );
  }
  const screen = SCREENS.find((s) => s.id === route.screen);
  return (
    <Project.Provider value={context}>
      <div className="flex min-h-screen flex-col lg:h-screen print:block print:h-auto">
        <a href="#content" onClick={(e) => { e.preventDefault(); document.getElementById("content")?.focus(); }}
          className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-card focus:p-3">Skip to content</a>
        <header className="relative z-30 flex h-14 flex-none items-stretch gap-3 border-b border-rule bg-card px-3.5 lg:h-16 lg:gap-5 lg:px-5 print:hidden">
          <a href="#/" className="self-center font-head text-title font-extrabold no-underline">OwnIt</a>
          <span className="hidden max-w-44 self-center truncate text-muted xl:block" title={context.summary.name}>{context.summary.name}</span>
          <nav aria-label="Screens" className="hidden lg:block">
            <ul className="flex h-full">
              {SCREENS.map((s) => (
                <li key={s.id} className="flex">
                  <a href={link(id, s.id)} aria-current={s === screen ? "page" : undefined} aria-label={s.short ? s.name : undefined}
                    className="flex items-center border-y-4 border-transparent px-2.5 font-semibold whitespace-nowrap no-underline hover:border-b-quiet-line aria-[current=page]:border-b-ink xl:px-3.5">{s.short ?? s.name}</a>
                </li>
              ))}
            </ul>
          </nav>
          <div className="ml-auto flex min-w-0 items-center gap-2 lg:gap-3">
            <a href={link(id, "report")} className="block w-32 no-underline sm:w-48 xl:w-64" title="Your ownership. Open the report."><Meter ownership={context.summary.ownership} lands={context.map.lands} /></a>
            <ThemeButton />
          </div>
          <PhoneMenu id={id} current={screen?.id} />
        </header>
        <main id="content" tabIndex={-1} className="min-h-0 flex-1 focus:outline-none lg:overflow-y-auto print:overflow-visible">
          {screen ? screen.show(route) : <Empty title="This page does not exist"><p>The address is wrong, or the page has moved. Your project is safe.</p><a className="btn btn-go" href={link(id, "map")}>Go to the map</a></Empty>}
        </main>
      </div>
    </Project.Provider>
  );
}

/** One row on a phone: the menu opens over the page. */
function PhoneMenu({ id, current }: { id: string; current?: string }) {
  const [open, setOpen] = useState(false);
  useEffect(() => { const close = () => setOpen(false); window.addEventListener("hashchange", close); return () => window.removeEventListener("hashchange", close); }, []);
  return (
    <div className="flex items-center lg:hidden" onKeyDown={(e) => { if (e.key === "Escape") setOpen(false); }}>
      <button className="btn btn-small px-2!" aria-expanded={open} aria-controls="menu" aria-label="Menu" onClick={() => setOpen(!open)}><Icon name={open ? "cross" : "menu"} size={20} /></button>
      {open && (
        <nav id="menu" aria-label="All screens" className="absolute inset-x-0 top-full border-b border-rule bg-card px-3.5 py-2 shadow-[0_12px_24px_-12px_var(--ink)]">
          <ul>
            {SCREENS.map((s) => (
              <li key={s.id}><a href={link(id, s.id)} aria-current={s.id === current ? "page" : undefined} onClick={() => setOpen(false)}
                className="flex items-center gap-3 rounded-box px-3 py-3 text-lead font-semibold no-underline aria-[current=page]:bg-ink aria-[current=page]:text-card"><Icon name={s.icon} size={22} />{s.name}</a></li>
            ))}
          </ul>
        </nav>
      )}
    </div>
  );
}
