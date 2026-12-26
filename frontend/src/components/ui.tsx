import { useEffect, useRef, type ReactNode } from "react";
import type { CodeBlock, Evidence, Ownership, State } from "../lib/api";
import type { Land } from "../lib/mapModel";
import type { Hue } from "../lib/palette";
import { Icon, type IconName } from "./Icon";

export const STATE_NAMES: Record<State, string> = { unknown: "Not started", seen: "Seen", practised: "Practised", owned: "Owned" };
export const STATE_HELP: Record<State, string> = {
  unknown: "You have not looked at it yet.",
  seen: "You opened it. Looking alone does not count.",
  practised: "One correct answer. One more, of a different kind, and it is yours.",
  owned: "Correct answers to two different kinds of question.",
};

/** The state as a small province: pattern, outline and check mark say it too, not only the colour. */
export function StateMark({ state, size = 20, hue }: { state: State; size?: number; hue?: Hue }) {
  return (
    <span data-hue={hue} aria-hidden style={{ width: size * 1.3, height: size * 0.9 }}
      className={`inline-flex flex-none items-center justify-center rounded-[4px] border-[1.75px] ${{ unknown: "border-dashed bg-card", seen: "bg-card", practised: "stripes", owned: "bg-full text-on" }[state]} border-full`}>
      {state === "owned" && <Icon name="check" size={size * 0.72} weight={3} />}
    </span>
  );
}

export function StateLabel({ state, hue }: { state: State; hue?: Hue }) {
  return <span className="inline-flex items-center gap-1.5 whitespace-nowrap"><StateMark state={state} hue={hue} size={17} />{STATE_NAMES[state]}</span>;
}

/** A dot of land in the colour of its island. */
export const Dot = ({ hue, size = 14 }: { hue: Hue; size?: number }) => <span aria-hidden data-hue={hue} className="inline-block flex-none rounded-[4px] bg-full" style={{ width: size, height: size }} />;

/** Computed facts and AI text must never look alike: a solid frame with brackets here, dots and a speech bubble there. */
export function FromCode({ file, line, children }: { file?: string; line?: number; children?: ReactNode }) {
  return (
    <span className="inline-flex max-w-full flex-wrap items-center gap-x-2 gap-y-1 text-small text-muted">
      <span className="inline-flex items-center gap-1 rounded-[5px] border-[1.5px] border-ink px-1.5 text-tiny font-bold whitespace-nowrap text-ink"><Icon name="code" size={14} weight={2.2} />From your code</span>
      {file && <code>{file}{line ? `:${line}` : ""}</code>}
      {children}
    </span>
  );
}

export function Title({ children, sub, className = "" }: { children: ReactNode; sub?: ReactNode; className?: string }) {
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => ref.current?.focus({ preventScroll: true }), []);
  return (
    <header className={className}>
      <h1 ref={ref} tabIndex={-1}>{children}</h1>
      {sub && <div className="mt-2 max-w-[62ch] text-muted">{sub}</div>}
    </header>
  );
}

export function Loading({ text = "Loading" }: { text?: string }) {
  return <p role="status" className="p-6 text-muted">{text}…</p>;
}

/** A real problem. Red, because something failed. */
export function Problem({ text, retry, children }: { text: string; retry?: () => void; children?: ReactNode }) {
  return (
    <div role="alert" className="flex gap-3 rounded-box border-[1.5px] border-fail bg-card p-4">
      <Icon name="cross" size={22} weight={2.6} className="mt-0.5 text-fail" />
      <div className="min-w-0"><p className="font-semibold break-words">{text}</p>
        {(retry || children) && <div className="mt-3 flex flex-wrap gap-2">
          {retry && <button className="btn btn-small" onClick={retry}>Try again</button>}
          {children}
        </div>}
      </div>
    </div>
  );
}

/** Nothing to show here, and that is fine. Never red. */
export function Empty({ title, children, icon = "map" }: { title: ReactNode; children?: ReactNode; icon?: IconName }) {
  return (
    <div className="grid min-h-full place-items-center bg-sea p-6">
      <div className="panel w-full max-w-lg p-7 text-center">
        <svg viewBox="0 0 200 90" className="mx-auto w-44" aria-hidden data-hue="teal">
          <path d="M34 48C28 24 62 14 100 16s74 4 70 30-32 32-72 30-58-4-64-28z" fill="var(--t)" stroke="var(--c)" strokeWidth="2.5" />
          <path d="M8 74q6-6 12 0t12 0M168 80q6-6 12 0t12 0M172 14q5-5 10 0t10 0" fill="none" stroke="var(--wave)" strokeWidth="2.5" strokeLinecap="round" />
          <g transform="translate(85 31) scale(1.5)" className="text-ink"><Icon name={icon} size={20} /></g>
        </svg>
        <h1 className="mt-4 text-title!">{title}</h1>
        <div className="mt-2 [&_.btn]:mt-4">{children}</div>
      </div>
    </div>
  );
}

export function Note({ children, icon = "maybe" }: { children: ReactNode; icon?: IconName }) {
  return <div className="note"><Icon name={icon} size={18} className="mt-0.5" /><div className="min-w-0">{children}</div></div>;
}

export function Code({ block, hot = [], label, className = "max-h-96" }: { block: CodeBlock; hot?: number[]; label?: string; className?: string }) {
  const box = useRef<HTMLDivElement>(null);
  const first = hot[0];
  useEffect(() => {
    const line = box.current?.querySelector<HTMLElement>('[data-hot="true"]');
    if (box.current) box.current.scrollTop = line ? Math.max(0, line.offsetTop - box.current.offsetTop - 70) : 0;
  }, [first, block.file, block.start]);
  // Common indentation is cut, so narrow panels show code and not empty space.
  const indent = (text: string) => text.length - text.trimStart().length;
  const shared = Math.min(...block.lines.filter((l) => l.trim()).map(indent), 40);
  return (
    <div ref={box} className={`codebox py-2 ${className}`} tabIndex={0} role="region" aria-label={label ?? `Code from ${block.file}`}>
      {block.lines.map((text, i) => {
        const line = text.slice(shared);
        return <div key={i} className="codeline" data-hot={hot.includes(block.start + i)}><span>{block.start + i}</span><span style={{ "--in": Math.min(24, indent(line)) } as React.CSSProperties}>{line || " "}</span></div>;
      })}
    </div>
  );
}

/** The reasons, in order, as stops on a way. Each has its place in the code. */
export function Chain({ steps, tone, hueOf }: { steps: Evidence[]; tone?: "fail"; hueOf?: (file: string) => Hue }) {
  return (
    <ol>
      {steps.map((step, i) => (
        <li key={i} className="relative flex gap-3 pb-4 last:pb-0">
          {i < steps.length - 1 && <span aria-hidden className={`absolute top-6 bottom-[-2px] left-[13px] w-[3px] ${tone ? "bg-fail" : "bg-quiet-line"}`} />}
          <span data-hue={hueOf?.(step.file) ?? "none"} className={`relative flex h-7 w-7 flex-none items-center justify-center rounded-full text-tiny font-bold ${tone ? "bg-fail text-on" : "bg-ink text-card"}`}>{i + 1}</span>
          <span className="min-w-0 pt-0.5"><span className="block font-semibold">{step.text}</span><code className="text-small text-muted">{step.file}:{step.line}</code></span>
        </li>
      ))}
    </ol>
  );
}

/** Ownership in the colours of the islands: it shows where you are strong, not only how much. */
export function Meter({ ownership, lands, big = false }: { ownership: Ownership; lands: Land[]; big?: boolean }) {
  const { score, counts, core } = ownership;
  const parts = lands.filter((l) => l.weight > 0);
  return (
    <div className="w-full" role="img" aria-label={core === 0 ? "No score: this project has too little code." : `Ownership ${score} percent. ${counts.owned} of ${core} core functions owned, ${counts.practised} practised.`}>
      {!big && <div className="flex items-baseline justify-between gap-3 leading-none"><span className="text-tiny font-semibold">You own</span><strong className="font-head text-lead font-extrabold tabular-nums">{core > 0 ? `${score}%` : "no score"}</strong></div>}
      <div className={`flex gap-[3px] ${big ? "h-6" : "mt-1.5 h-3"}`}>
        {parts.length === 0 && <span className="flex-1 rounded-[3px] bg-quiet" />}
        {parts.map((l) => (
          <span key={l.folder} data-hue={l.hue} className="overflow-hidden rounded-[3px] bg-tint" style={{ flex: `${l.weight} 1 0` }}>
            <span className="block h-full bg-full transition-[width] duration-700 ease-out" style={{ width: `${(100 * l.ownedWeight) / l.weight}%` }} />
          </span>
        ))}
      </div>
    </div>
  );
}
