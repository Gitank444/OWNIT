import { expect, test, type Page } from "@playwright/test";
import { spawn } from "node:child_process";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { openDemo, score } from "./helpers";

const folder = resolve("test-results/small-shop");
const code = (load: string) => `from fastapi import FastAPI

app = FastAPI()


def load_items(kind):
${load}


def count_visits(day):
    total = day * 2
    return total


@app.get("/items")
def items(kind: int):
    return load_items(kind)


@app.get("/visits")
def visits(day: int):
    return count_visits(day)
`;

async function open(page: Page, source: string) {
  await page.goto("/");
  await page.getByLabel(/GitHub link or folder/i).fill(source);
  await page.getByRole("button", { name: /Draw my map|Read|Open|Start/ }).first().click();
}

test("problems with the source are explained, and nothing is stuck", async ({ page }) => {
  await open(page, "https://example.com/some/repo");
  await expect(page.getByRole("alert")).toContainText(/github/i);
  await open(page, "https://github.com/ownit-no-such-user-x/ownit-no-such-repo-x");
  await expect(page.getByRole("alert")).toContainText(/not found|private|could not/i, { timeout: 30_000 });
  await open(page, "C:\\this\\folder\\does\\not\\exist");
  await expect(page.getByRole("alert")).toBeVisible();
  await page.goto("/#/p/doesnotexist/map");
  await expect(page.getByRole("link", { name: "Back to start" })).toBeVisible();
});

test("progress stays for unchanged code and starts again for changed code", async ({ page, request }) => {
  mkdirSync(folder, { recursive: true });
  writeFileSync(`${folder}/main.py`, code("    found = [kind]\n    return found"));
  await open(page, folder);
  await page.waitForURL(/#\/p\/\w+\/map/);
  const id = page.url().match(/#\/p\/(\w+)/)![1]!;
  for (const [name, endpoint] of [["load_items", "GET /items"], ["count_visits", "GET /visits"]]) {
    await page.goto(`/#/p/${id}/break?target=${encodeURIComponent(`main.py::${name}`)}`);
    await page.getByRole("checkbox", { name: endpoint! }).check();
    await page.getByRole("button", { name: "Break it" }).click();
    await expect(page.getByRole("heading", { name: "Exactly right." })).toBeVisible();
  }
  writeFileSync(`${folder}/main.py`, code("    found = [kind, kind]\n    return found"));
  await page.goto(`/#/p/${id}/map`);
  await page.getByRole("button", { name: "Read the code again" }).click();
  const state = async (name: string) => ((await (await request.get(`/api/projects/${id}/node?id=main.py::${name}`)).json()) as { state: string }).state;
  await expect.poll(() => state("load_items")).toBe("unknown");
  expect(await state("count_visits")).toBe("practised");
});

test("a real GitHub project goes through every screen", async ({ page }) => {
  await open(page, "https://github.com/langchain-ai/react-agent");
  await page.waitForURL(/#\/p\/\w+\/map/, { timeout: 40_000 });
  const id = page.url().match(/#\/p\/(\w+)/)![1]!;
  await expect(page.getByRole("button", { name: /graph\.py/ }).first()).toBeVisible();
  for (const [screen, name] of [["flow", /Watch a request|Watch/], ["break", "Break it"], ["learn", /./], ["interview", "Mock interview"], ["report", /What you own in/]] as const) {
    await page.goto(`/#/p/${id}/${screen}`);
    await expect(page.getByRole("heading", { level: 1, name }).first()).toBeVisible();
    await expect(page.getByRole("main").getByRole("alert")).toHaveCount(0);
  }
  await page.goto(`/#/p/${id}/practice`);
  await expect(page.getByText(/Question 1 of/)).toBeVisible();
});

test("without AI: lesson, whole interview, report and file", async ({ page, request }) => {
  const id = await openDemo(page);
  await page.getByRole("link", { name: "Learn", exact: true }).click();
  await page.getByRole("link", { name: /LangGraph and agents/ }).click();
  await expect(page.getByText("app/graph/build.py:8")).toBeVisible();
  await page.getByRole("link", { name: "Interview", exact: true }).click();
  await expect(page.getByText(/AI feedback is off/)).toBeVisible();
  await page.getByRole("button", { name: "Start the interview" }).click();
  for (let i = 1; i <= 8; i++) {
    await expect(page.getByText(`Question ${i} of 8`)).toBeVisible();
    await expect(page.getByText("From your code")).toHaveCount(0); // no hints before the answer
    await page.getByLabel("Your answer").fill("My own words.");
    await page.getByRole("button", { name: /strong answer contains/ }).click();
    await page.getByRole("checkbox").first().check();
    await page.getByRole("button", { name: "Save my marks" }).click();
    await page.getByRole("button", { name: i === 8 ? "See the result" : "Next question" }).click();
  }
  await expect(page.getByRole("heading", { name: /Interview readiness: \d+%/ })).toBeVisible();
  const before = await score(request, id);
  await page.getByRole("link", { name: "Report", exact: true }).click();
  await expect(page.getByText(/self-assessed/)).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "Save as Markdown" }).click();
  expect((await download).suggestedFilename()).toBe("ownit-report.md");
  expect(await score(request, id)).toBe(before);
});

test("progress is still there after a restart", async ({ request }) => {
  const port = 8398, base = `http://127.0.0.1:${port}`, data = resolve("test-results/restart-data");
  rmSync(data, { recursive: true, force: true });
  const python = resolve("..", process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python");
  const run = async <T>(work: () => Promise<T>): Promise<T> => {
    const server = spawn(python, ["-m", "ownit", "--no-browser"], {
      env: { ...process.env, PYTHONPATH: resolve("../backend"), OWNIT_PORT: String(port), OWNIT_DATA_DIR: data, OWNIT_LLM: "off" },
    });
    const ended = new Promise((done) => server.once("exit", done));
    try {
      await expect.poll(() => request.get(`${base}/api/health`).then((r) => r.ok(), () => false), { timeout: 20_000 }).toBe(true);
      return await work();
    } finally { server.kill(); await ended; }
  };
  type Row = { id: string };
  const node = "app/rag/retriever.py::retrieve";
  const id = await run(async () => {
    await request.post(`${base}/api/projects`, { data: { kind: "demo" } });
    await expect.poll(async () => ((await (await request.get(`${base}/api/projects`)).json()) as Row[]).length).toBe(1);
    const project = ((await (await request.get(`${base}/api/projects`)).json()) as Row[])[0]!.id;
    const answer = await request.post(`${base}/api/projects/${project}/break`, { data: { target: node, scenario: "crash", prediction: ["POST /ask", "GET /search"] } });
    expect(((await answer.json()) as { correct: boolean }).correct).toBe(true);
    return project;
  });
  const state = await run(async () => ((await (await request.get(`${base}/api/projects/${id}/node?id=${node}`)).json()) as { state: string }).state);
  expect(state).toBe("practised");
});
