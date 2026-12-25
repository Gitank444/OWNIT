import { useMemo } from "react";
import { ThemeButton } from "../components/ThemeButton";
import { Loading, Problem, ScaleBar } from "../components/ui";
import { projectUrl, useData, type Summary } from "../lib/api";
import { Project } from "../lib/project";
import { link, type Route } from "../lib/router";
import { BreakScreen } from "./BreakScreen";
import { FlowScreen } from "./FlowScreen";
import { InterviewScreen } from "./InterviewScreen";
import { LearnScreen } from "./LearnScreen";
import { MapScreen } from "./MapScreen";
import { PracticeScreen } from "./PracticeScreen";
import { ReportScreen } from "./ReportScreen";

const SCREENS: { id: string; name: string; show: (route: Route) => React.ReactNode }[] = [
  { id: "map", name: "Map", show: (r) => <MapScreen params={r.params} /> },
  { id: "flow", name: "Watch a request", show: (r) => <FlowScreen params={r.params} /> },
  { id: "break", name: "Break it", show: (r) => <BreakScreen params={r.params} /> },
  { id: "practice", name: "Practice", show: (r) => <PracticeScreen key={r.params.toString()} params={r.params} /> },
  { id: "learn", name: "Learn", show: (r) => <LearnScreen params={r.params} /> },
  { id: "interview", name: "Interview", show: () => <InterviewScreen /> },
  { id: "report", name: "Report", show: () => <ReportScreen /> },
];

export function Workspace({ id, route }: { id: string; route: Route }) {
  const { data, error, reload } = useData<Summary>(projectUrl(id));
  const context = useMemo(() => (data ? { summary: data, reload } : null), [data, reload]);
  if (!context) {
    return (
      <main className="mx-auto max-w-2xl p-6">
        {error ? <Problem text={error} retry={reload}><a className="btn btn-small" href="#/">Back to start</a></Problem> : <Loading text="Opening your map" />}
      </main>
    );
  }
  const screen = SCREENS.find((s) => s.id === route.screen);
  return (
    <Project.Provider value={context}>
      <div className="flex min-h-screen flex-col lg:h-screen">
        <a href="#content" onClick={(e) => { e.preventDefault(); document.getElementById("content")?.focus(); }}
          className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-sheet focus:p-3">Skip to content</a>
        <header className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-ink bg-sheet px-4 py-2">
          <div className="flex min-w-0 items-baseline gap-3">
            <a href="#/" className="font-head text-xl font-bold text-ink no-underline">OwnIt</a>
            <span className="max-w-56 truncate text-pencil" title={context.summary.name}>{context.summary.name}</span>
          </div>
          <nav aria-label="Screens" className="order-3 w-full overflow-x-auto xl:order-none xl:w-auto">
            <ul className="flex gap-1">
              {SCREENS.map((s) => (
                <li key={s.id}>
                  <a href={link(id, s.id)} aria-current={s === screen ? "page" : undefined}
                    className="block whitespace-nowrap border-b-[3px] border-transparent px-2.5 py-1.5 font-semibold text-ink no-underline hover:bg-water-soft aria-[current=page]:border-water aria-[current=page]:text-water">{s.name}</a>
                </li>
              ))}
            </ul>
          </nav>
          <div className="ml-auto flex items-center gap-4"><div className="hidden w-44 sm:block"><ScaleBar ownership={context.summary.ownership} /></div><ThemeButton /></div>
        </header>
        <main id="content" tabIndex={-1} className="min-h-0 flex-1 lg:overflow-y-auto focus:outline-none">
          {screen ? screen.show(route) : <div className="p-6"><Problem text="This page does not exist."><a className="btn btn-small" href={link(id, "map")}>Go to the map</a></Problem></div>}
        </main>
      </div>
    </Project.Provider>
  );
}
