import type { Hue } from "../lib/palette";
import { Icon, type IconName } from "./Icon";

export interface Stop { name: string; place: string; hue: Hue; tone: "fail" | "may" | "now" | "past"; icon?: IconName; delay?: number }

/** A way through the project as stops from top to bottom: the picture for phones, where a map would be too small. */
export function Trail({ stops, label }: { stops: Stop[]; label: string }) {
  return (
    <ol aria-label={label} className="rounded-panel bg-sea p-4">
      {stops.map((s, i) => (
        <li key={`${i}${s.name}`} className="trail-stop relative pb-6 last:pb-0" style={{ animationDelay: `${s.delay ?? 0}s` }} data-hue={s.hue}>
          {i < stops.length - 1 && <span aria-hidden className={`absolute bottom-0 left-6 h-6 ${s.tone === "fail" ? "w-[7px] bg-fail" : s.tone === "may" ? "w-0 border-l-[5px] border-dashed border-fail" : "w-[4px] bg-ink"}`} />}
          <div className={`flex items-center gap-3 rounded-box border-[2.5px] px-3.5 py-2.5 ${{ fail: "border-fail bg-fail text-on", may: "border-dashed border-fail bg-fail-soft", now: "border-ink bg-full text-on", past: "border-full bg-card" }[s.tone]}`}>
            <Icon name={s.icon ?? ({ fail: "cross", may: "maybe", now: "play", past: "check" } as const)[s.tone]} weight={2.6} />
            <span className="min-w-0"><span className="block font-semibold break-words">{s.name}</span><span className={`block text-tiny break-words ${s.tone === "past" ? "text-muted" : ""}`}>{s.place}</span></span>
          </div>
        </li>
      ))}
    </ol>
  );
}
