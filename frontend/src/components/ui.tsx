import { useEffect, useRef, type ReactNode } from "react";
import type { CodeBlock, Evidence, Ownership, State } from "../lib/api";

export const STATE_NAMES: Record<State, string> = { unknown: "Not started", seen: "Seen", practised: "Practised", owned: "Owned" };
export const STATE_HELP: Record<State, string> = {
  unknown: "You have not looked at it yet.",
  seen: "You opened it. Looking alone does not count.",
  practised: "One correct answer. One more, of a different kind, and it is yours.",
  owned: "Correct answers to two different kinds of question.",
};

/** The state as a shape, so colour is never the only signal. */
export function StateMark({ state, size = 13 }: { state: State; size?: number }) {
  const colour = { unknown: "var(--pencil)", seen: "var(--pencil)", practised: "var(--ochre)", owned: "var(--land)" }[state];
  return (
    <svg width={size} height={size} viewBox="0 0 14 14" aria-hidden className="flex-none">
      <circle cx="7" cy="7" r="5.6" fill={state === "owned" ? colour : "none"} stroke={colour} strokeWidth="1.6" strokeDasharray={state === "unknown" ? "2.2 2.2" : undefined} />
      {state === "seen" && <circle cx="7" cy="7" r="1.7" fill={colour} />}
      {state === "practised" && <path d="M7 1.4a5.6 5.6 0 0 1 0 11.2z" fill={colour} />}
      {state === "owned" && <path d="M4.2 7.2l2 2 3.6-4.2" fill="none" stroke="var(--sheet)" strokeWidth="1.7" />}
    </svg>
  );
}

export function StateLabel({ state }: { state: State }) {
  return <span className="inline-flex items-center gap-1.5 whitespace-nowrap"><StateMark state={state} />{STATE_NAMES[state]}</span>;
}

/** Computed facts and AI text must never look alike. */
export function FromCode({ file, line, children }: { file?: string; line?: number; children?: ReactNode }) {
  return (
    <span className="inline-flex flex-wrap items-center gap-x-1.5 text-sm text-pencil">
      <span className="border border-water px-1.5 font-semibold text-water">From your code</span>
      {file && <code>{file}{line ? `:${line}` : ""}</code>}
      {children}
    </span>
  );
}

export function Title({ children, sub }: { children: ReactNode; sub?: ReactNode }) {
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => ref.current?.focus({ preventScroll: true }), []);
  return (
    <header className="mb-4">
      <h1 ref={ref} tabIndex={-1}>{children}</h1>
      {sub && <p className="mt-1 max-w-[70ch] text-pencil">{sub}</p>}
    </header>
  );
}

export function Loading({ text = "Loading" }: { text?: string }) {
  return <p role="status" className="p-6 text-pencil">{text}…</p>;
}

export function Problem({ text, retry, children }: { text: string; retry?: () => void; children?: ReactNode }) {
  return (
    <div role="alert" className="border-l-4 border-flare bg-sheet p-4">
      <p className="font-semibold">{text}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        {retry && <button className="btn btn-small" onClick={retry}>Try again</button>}
        {children}
      </div>
    </div>
  );
}

export function Code({ block, hot = [], label, className = "max-h-96" }: { block: CodeBlock; hot?: number[]; label?: string; className?: string }) {
  const box = useRef<HTMLDivElement>(null);
  const first = hot[0];
  useEffect(() => {
    const line = box.current?.querySelector<HTMLElement>('[data-hot="true"]');
    if (box.current) box.current.scrollTop = line ? Math.max(0, line.offsetTop - box.current.offsetTop - 70) : 0;
  }, [first, block.file, block.start]);
  return (
    <div ref={box} className={`codebox py-2 ${className}`} tabIndex={0} role="region" aria-label={label ?? `Code from ${block.file}`}>
      {block.lines.map((text, i) => (
        <div key={i} className="codeline" data-hot={hot.includes(block.start + i)}><span>{block.start + i}</span>{text || " "}</div>
      ))}
    </div>
  );
}

/** The reasons, in order, each with its place in the code. */
export function Chain({ steps }: { steps: Evidence[] }) {
  return (
    <ol className="space-y-2">
      {steps.map((step, i) => (
        <li key={i} className="flex gap-3">
          <span className="mt-0.5 flex h-6 w-6 flex-none items-center justify-center border border-pencil font-mono text-xs">{i + 1}</span>
          <span><span className="block">{step.text}</span><code className="text-sm text-pencil">{step.file}:{step.line}</code></span>
        </li>
      ))}
    </ol>
  );
}

/** Ownership drawn as the scale bar of a map. */
export function ScaleBar({ ownership }: { ownership: Ownership }) {
  const { score, counts, core } = ownership;
  return (
    <div className="w-full max-w-56" role="img" aria-label={`Ownership ${score} percent. ${counts.owned} of ${core} core functions owned, ${counts.practised} practised.`}>
      <div className="flex items-baseline justify-between text-sm"><span>Ownership</span><strong className="font-head text-lg leading-none">{score}%</strong></div>
      <div className="relative mt-1 h-2.5 border border-ink bg-sheet">
        <div className="absolute inset-y-0 left-0 bg-land transition-[width] duration-700" style={{ width: `${score}%` }} />
        {[25, 50, 75].map((at) => <span key={at} className="absolute inset-y-0 w-px bg-ink" style={{ left: `${at}%` }} />)}
      </div>
    </div>
  );
}
