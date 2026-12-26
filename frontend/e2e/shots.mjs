// Takes a picture of every screen, to look at. Needs a running server: node e2e/shots.mjs http://127.0.0.1:8321 out-folder [filter] [sizes] [project id]
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";

const [base, out, filter = "", sizes = "1440", chosen] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const api = async (path, body) => (await fetch(base + path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {})).json();
let project = chosen;
if (!project) {
  let job = await api("/api/projects", { kind: "demo" });
  while (job.state === "running") { await new Promise((r) => setTimeout(r, 200)); job = await api(`/api/jobs/${job.id}`); }
  project = job.project;
}
const home = `${base}/#/p/${project}`;
const wait = (page, ms = 700) => page.waitForTimeout(ms);
const target = encodeURIComponent("app/rag/retriever.py::retrieve");

const screens = {
  start: async (p) => { await p.goto(`${base}/#/`); await wait(p, 3000); },
  map: async (p) => { await p.goto(`${home}/map`); await wait(p, 1200); },
  "map-node": async (p) => { await p.goto(`${home}/map?node=${target}`); await wait(p, 1200); await p.getByRole("button", { name: /^app\/rag\/store\.py|^file app\/rag\/store/ }).click(); await wait(p); },
  "map-list": async (p) => { await p.goto(`${home}/map`); await p.getByRole("button", { name: "List", exact: true }).click(); },
  flow: async (p) => { await p.goto(`${home}/flow?entry=POST%20%2Fask`); for (let i = 0; i < 6; i++) await p.getByRole("button", { name: "Next", exact: true }).click(); await wait(p, 1500); },
  "break-choose": async (p) => { await p.goto(`${home}/break`); },
  "break-predict": async (p) => { await p.goto(`${home}/break?target=${target}`); await p.getByRole("checkbox", { name: "POST /ask" }).check(); await wait(p); },
  "break-result": async (p) => { await p.goto(`${home}/break?target=${target}`); await p.getByRole("checkbox", { name: "POST /ask" }).check(); await p.getByRole("button", { name: "Break it" }).click(); await wait(p, 4500); },
  practice: async (p) => { await p.goto(`${home}/practice`); await wait(p); },
  "practice-result": async (p) => { await p.goto(`${home}/practice?node=${target}`); await p.locator("fieldset input").first().check(); await p.getByRole("button", { name: "Check my answer" }).click(); await wait(p, 1500); },
  "practice-end": async (p) => {
    await p.goto(`${home}/practice`);
    for (let i = 0; i < 5; i++) {
      await p.getByText(`Question ${i + 1} of 5`).waitFor();
      if (await p.locator("fieldset input").count()) await p.locator("fieldset input").first().check();
      await p.getByRole("button", { name: "Check my answer" }).click(); await p.getByRole("button", { name: /Next question|Finish/ }).click();
    }
    await wait(p, 900);
  },
};
const extra = await import("./shots-more.mjs").then((m) => m.more({ home, wait }), () => ({}));

const browser = await chromium.launch();
for (const width of sizes.split(",").map(Number)) {
  await Promise.all(["light", "dark"].map(async (theme) => { // both themes at once
    const page = await browser.newPage({ viewport: { width, height: width < 500 ? 844 : 900 }, colorScheme: theme });
    page.setDefaultTimeout(5000);
    page.on("pageerror", (e) => console.log("PAGE ERROR", e.message));
    page.on("console", (m) => { if (m.type() === "error") console.log("CONSOLE", m.text()); });
    for (const [name, open] of Object.entries({ ...screens, ...extra })) {
      if (filter && !name.match(filter)) continue;
      try { await open(page); await wait(page, 300); } catch (e) { console.log("FAILED", name, theme, e.message.split("\n")[0]); }
      await page.screenshot({ path: `${out}/${name}-${theme}-${width}.png`, fullPage: width < 1000 });
      const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      if (wide > 0) console.log("OVERFLOW", name, theme, width, wide);
    }
    await page.close();
  }));
}
await browser.close();
