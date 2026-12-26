import type { ReactNode } from "react";
import { Icon, type IconName } from "./Icon";

const Stop = ({ children, icon, strong = false }: { children: ReactNode; icon?: IconName; strong?: boolean }) => (
  <span className={`inline-flex items-center gap-2 rounded-box border-[1.75px] border-ink px-3 py-2 font-semibold ${strong ? "bg-ink text-card" : "bg-card"}`}>{icon && <Icon name={icon} />}{children}</span>
);
const Arrow = () => <Icon name="next" size={20} />;

/** Stops from left to right. They wrap on a phone, and each arrow stays with the stop it leads to. */
function Row({ title, stops }: { title: string; stops: ReactNode[] }) {
  return (
    <div><h3 className="mb-2.5">{title}</h3>
      <ol className="flex flex-wrap items-center gap-x-2 gap-y-3">{stops.map((s, i) => <li key={i} className="flex items-center gap-2">{i > 0 && <Arrow />}{s}</li>)}</ol></div>
  );
}

const Store = () => <Stop icon="database" strong>Vector store</Stop>;

const DIAGRAMS: Record<string, { says: string; draw: () => ReactNode }> = {
  rag: {
    says: "The vector store connects both rows. If the right passage is not found there, the model never sees it.",
    draw: () => <div className="space-y-6">
      <Row title="Before, once" stops={[<Stop key="d">Documents</Stop>, <Stop key="c">Chunks</Stop>, <Stop key="e">Embeddings</Stop>, <Store key="s" />]} />
      <Row title="For each question" stops={[<Stop key="q">Question</Stop>, <Stop key="e">Embedding</Stop>, <Store key="s" />, <Stop key="c">Closest chunks</Stop>, <Stop key="p">Prompt</Stop>, <Stop key="m" icon="model">Model</Stop>, <Stop key="a">Answer</Stop>]} />
    </div>,
  },
  vector_search: {
    says: "The store always returns the closest entries. Closest does not mean close: a minimum score drops bad matches.",
    draw: () => <Row title="One search" stops={[<Stop key="q">Question</Stop>, <Stop key="v">Vector</Stop>, <Stop key="s" icon="database" strong>Compare with stored vectors</Stop>, <Stop key="k">The k closest</Stop>, <Stop key="m">Drop low scores</Stop>]} />,
  },
  langgraph: {
    says: "This is the example below. The state travels along every arrow, and each node can change it.",
    draw: () => (
      <svg viewBox="0 0 420 212" role="img" aria-label="Retrieve leads to grade. If the passages are good, grade leads to answer. If they are bad, it leads to rewrite, and rewrite leads back to retrieve." className="block w-full max-w-lg text-ink">
        <defs><marker id="loop-tip" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="11" markerHeight="11" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0 10 5 0 10z" fill="var(--ink)" /></marker></defs>
        <g fill="none" stroke="var(--ink)" strokeWidth="2.4" markerEnd="url(#loop-tip)">
          <path d="M114 52h36" /><path d="M264 52h44" /><path d="M207 76v66" /><path d="M150 166H68q-10 0-10-10V80" />
        </g>
        {([[4, 28, 110, "retrieve"], [152, 28, 110, "grade"], [310, 28, 106, "answer"], [152, 144, 110, "rewrite"]] as const).map(([x, y, w, name]) => (
          <g key={name}><rect x={x} y={y} width={w} height="46" rx="9" fill={name === "grade" ? "var(--ink)" : "var(--card)"} stroke="var(--ink)" strokeWidth="1.75" />
            <text x={x + w / 2} y={y + 28} textAnchor="middle" fontSize="16" fontWeight="650" fill={name === "grade" ? "var(--card)" : "var(--ink)"}>{name}</text></g>
        ))}
        <g fontSize="14.5" fontWeight="600" fill="var(--ink)"><text x="284" y="40" textAnchor="middle">ok</text><text x="217" y="114">bad</text><text x="68" y="190">try again</text></g>
      </svg>
    ),
  },
  http_rest: {
    says: "One request, one response. The status code says how it went before anybody reads the body.",
    draw: () => (
      <div className="grid max-w-2xl items-center gap-4 sm:grid-cols-[auto_1fr_auto]">
        <Stop>Client</Stop>
        <div className="space-y-3 text-small font-semibold">
          <p className="flex items-center gap-2 border-b-2 border-ink pb-1"><span className="min-w-0 flex-1"><code>GET /items/3</code>, headers, maybe a body</span><Icon name="next" className="max-sm:rotate-90" /></p>
          <p className="flex items-center gap-2 border-b-2 border-ink pb-1"><Icon name="back" className="max-sm:rotate-90" /><span className="min-w-0 flex-1">Status <code>200</code>, headers, usually a body</span></p>
        </div>
        <Stop icon="globe" strong>Server</Stop>
      </div>
    ),
  },
};

/** A small picture of the idea, for the lessons where one helps. */
export function Diagram({ concept }: { concept: string }) {
  const found = DIAGRAMS[concept];
  if (!found) return null;
  return <figure className="mt-4 rounded-panel bg-quiet p-5">{found.draw()}<figcaption className="mt-4 text-small">{found.says}</figcaption></figure>;
}
