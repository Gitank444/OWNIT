/** Names for a small box, and lines that can be followed. */

/** All names if they fit. Otherwise one real name and how many more there are: "POST /ask +1". `room` is in letters. */
export function summarise(names: string[], room: number): string {
  const all = names.join(", ");
  if (names.length < 2 || all.length <= room) return all;
  const more = ` +${names.length - 1}`, left = Math.max(4, room - more.length);
  // The end says most: "GET /api/health" is "GET …/health", and "Library.add" is "add". The list beside the map has the full names.
  const short = (name: string) => (name.includes("/") ? name.replace(/\/.*(?=\/[^/]+\/?$)/, "…") : name.split(".").at(-1)!);
  const clear = names.map(short).sort((a, b) => Number(a.endsWith("}")) - Number(b.endsWith("}"))); // "…/{id}" says little
  const name = names.find((n) => n.length <= left) ?? clear.find((n) => n.length <= left);
  if (name) return name + more;
  const least = clear.reduce((a, b) => (b.length < a.length ? b : a));
  return `${least.slice(0, left - 1)}…${more}`;
}

interface Step { from: string; to: string; delay?: number; turn?: number }

const when = (s: Step) => s.turn ?? s.delay ?? 0;

/** One line to each place: the one on which the break arrives first. More lines would only cover each other. */
export function firstWays<T extends Step>(ways: T[], root: string | undefined): T[] {
  const first = new Map<string, T>();
  for (const way of ways) {
    const known = first.get(way.to);
    if (way.to !== root && (!known || when(way) < when(known))) first.set(way.to, way);
  }
  return ways.filter((w) => first.get(w.to) === w);
}
