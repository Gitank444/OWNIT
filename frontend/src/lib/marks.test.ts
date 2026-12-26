import { expect, test } from "vitest";
import { firstWays, summarise } from "./marks";

test("a small box shows a real name and how many more", () => {
  expect(summarise(["POST /ask", "GET /search"], 40)).toBe("POST /ask, GET /search");
  expect(summarise(["POST /ask", "GET /search"], 15)).toBe("POST /ask +1");
  expect(summarise(["DELETE /api/articles/{slug}/comments", "GET /tags", "GET /user"], 14)).toBe("GET /tags +2");
  expect(summarise(["GET /api/projects/{ident}", "GET /api/health"], 17)).toBe("GET …/health +1");
  expect(summarise(["ArticlesRepository.create", "ArticlesRepository.get"], 14)).toBe("create +1");
  expect(summarise(["a_very_long_function_name", "another_very_long_name"], 14)).toBe("another_ve… +1");
  expect(summarise(["only_one_long_name"], 5)).toBe("only_one_long_name");
});

test("the break reaches every place on one line, and every line starts at a place that is already broken", () => {
  const ways = [
    { from: "root", to: "a", delay: 0 }, { from: "a", to: "b", delay: 1 }, { from: "b", to: "a", delay: 2 },
    { from: "root", to: "c", delay: 0 }, { from: "b", to: "c", delay: 2 }, { from: "c", to: "root", delay: 1 }, { from: "c", to: "d", delay: 1 },
  ];
  const kept = firstWays(ways, "root");
  expect(kept.map((w) => `${w.from}>${w.to}`)).toEqual(["root>a", "a>b", "root>c", "c>d"]);
  const reached = new Set(["root"]);
  for (const w of [...kept].sort((x, y) => x.delay - y.delay)) { expect(reached.has(w.from)).toBe(true); reached.add(w.to); }
});
