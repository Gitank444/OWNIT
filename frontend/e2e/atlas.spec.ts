import { expect, test, type Page } from "@playwright/test";
import { resolve } from "node:path";
import { openDemo } from "./helpers";

const region = (page: Page) => page.getByRole("region", { name: /map of your project|way of this request|break spreads/i });

test("a request starts at its start point, and the first one is worth watching", async ({ page }) => {
  const id = await openDemo(page);
  await page.goto(`/#/p/${id}/flow`);
  await expect(page.getByLabel("Start at")).toHaveValue("POST /ask"); // not GET /health
  const marked = region(page).locator("[data-mark]");
  await expect(marked).toHaveCount(1);
  await expect(marked).toHaveAttribute("title", "app/routers/ask.py");
  await expect(marked).toHaveAttribute("data-mark", "now");
  // Four steps later the start is still marked, as the place where the way began.
  for (let i = 0; i < 4; i++) await page.getByRole("button", { name: "Next", exact: true }).click();
  await expect(region(page).locator('[data-mark="now"]')).toHaveAttribute("title", "app/graph/nodes.py");
  await expect(region(page).locator('[title="app/routers/ask.py"]')).toHaveAttribute("data-mark", "trail");
});

test("the map stays still, opens a file on the second click, and nothing covers it", async ({ page }) => {
  await openDemo(page);
  const place = async () => region(page).locator(".province").evaluateAll((all) => all.map((e) => { const r = e.getBoundingClientRect(); return [e.getAttribute("title"), Math.round(r.x), Math.round(r.y)].join(); }));
  await expect(region(page).locator(".province").first()).toBeVisible();
  const before = await place();
  const file = page.getByRole("button", { name: /^app\/rag\/retriever\.py/ });
  await file.click();
  await expect(page.getByRole("heading", { name: "retriever.py" })).toBeVisible();
  expect(await place()).toEqual(before);
  // Every file can be clicked in its middle: no control lies over it.
  const covered = await region(page).locator(".province").evaluateAll((all) => all.filter((e) => { const r = e.getBoundingClientRect(); return !e.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)); }).length);
  expect(covered).toBe(0);
  // No text on the map is smaller than 12 px.
  const small = await region(page).locator(".province-name, .province-sub, svg text").evaluateAll((all) => {
    const zoom = new DOMMatrix(getComputedStyle(document.querySelector(".react-flow__viewport")!).transform).a;
    return Math.min(...all.map((e) => parseFloat(getComputedStyle(e).fontSize) * zoom));
  });
  expect(small).toBeGreaterThanOrEqual(12);
  await file.click();
  await expect(region(page).getByRole("button", { name: "retrieve, Not started" })).toBeVisible();
  await page.getByRole("button", { name: "Whole map" }).click();
  await expect.poll(place).toEqual(before);
});

test("the drawing gives nothing away before the prediction", async ({ page }) => {
  const id = await openDemo(page);
  await page.goto(`/#/p/${id}/break?target=${encodeURIComponent("app/rag/retriever.py::retrieve")}`);
  const marked = region(page).locator("[data-mark]");
  await expect(marked).toHaveCount(1);
  await expect(marked).toHaveAttribute("title", "app/rag/retriever.py");
  await expect(region(page).locator(".way")).toHaveCount(0);
  await region(page).getByRole("button", { name: /^app\/feedback\.py/ }).click(); // no start point in it: nothing happens
  await expect(marked).toHaveCount(1);
  await page.getByRole("checkbox", { name: "GET /documents" }).check();
  await expect(region(page).locator('[title="app/routers/documents.py"]')).toHaveAttribute("data-mark", "said");
  await page.getByRole("button", { name: "Break it" }).click();
  await expect(region(page).locator('[title="app/routers/ask.py"]')).toHaveAttribute("data-mark", "fail");
  await expect(region(page).locator('[title="app/routers/documents.py"]')).not.toHaveAttribute("data-mark");
  await expect(page.getByText("not connected")).toBeVisible();
});

test("a path to a file asks for its folder, and a wrong address is not an error", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel(/GitHub link or folder/i).fill(resolve("package.json"));
  await page.getByRole("button", { name: "Draw my map" }).click();
  await expect(page.getByRole("alert")).toContainText("This is a file, not a folder");
  const id = await openDemo(page);
  await page.goto(`/#/p/${id}/nowhere`);
  await expect(page.getByRole("heading", { name: "This page does not exist" })).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("on a phone the score stays, the header is one row, and break and watch keep their picture", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  const id = await openDemo(page);
  await expect(page.getByRole("img", { name: /^Ownership/ })).toBeVisible();
  expect((await page.getByRole("banner").boundingBox())!.height).toBeLessThanOrEqual(64);
  await page.getByRole("button", { name: "Menu" }).click();
  await page.getByRole("link", { name: "Watch a request" }).click();
  await expect(page.getByRole("list", { name: "The way to the current step" }).getByText("POST /ask")).toBeVisible();
  await page.goto(`/#/p/${id}/break?target=${encodeURIComponent("app/rag/retriever.py::retrieve")}`);
  await page.getByRole("checkbox", { name: "GET /search" }).check();
  await page.getByRole("button", { name: "Break it" }).click();
  const way = page.getByRole("list", { name: "How the error reaches POST /ask" });
  await expect(way.getByRole("listitem").first()).toContainText("retrieve");
  await expect(way.getByRole("listitem").last()).toContainText("POST /ask");
});

test("five answers end with what changed, what was missed and one next step", async ({ page }) => {
  const id = await openDemo(page);
  await page.goto(`/#/p/${id}/practice`);
  for (let i = 1; i <= 5; i++) {
    await expect(page.getByText(`Question ${i} of 5`)).toBeVisible();
    const answers = page.locator("fieldset input");
    if (await answers.count()) await answers.first().check();
    await page.getByRole("button", { name: "Check my answer" }).click();
    await page.getByRole("button", { name: i === 5 ? "Finish" : "Next question" }).click();
  }
  const right = Number((await page.getByRole("heading", { level: 1 }).textContent())![0]);
  await expect(page.getByRole("heading", { name: /What changed on your map|Your map stays/ })).toBeVisible();
  await expect(page.getByText("Right answer:")).toHaveCount(5 - right);
  await expect(page.locator(".next")).toHaveCount(1);
});

test("a break shows real names, one line to each place, and the way to the start point you choose", async ({ page }) => {
  const id = await openDemo(page);
  await page.goto(`/#/p/${id}/break?target=${encodeURIComponent("app/rag/retriever.py::retrieve")}`);
  await page.getByRole("checkbox", { name: "GET /health" }).check();
  await page.getByRole("button", { name: "Break it" }).click();
  await expect(page.getByRole("heading", { name: "You said, the code says" })).toBeVisible();
  await expect(region(page).locator('[title="app/routers/ask.py"] .mark')).toContainText("POST /ask +1");
  await expect(region(page)).not.toContainText(/\d+ (start points|functions)/);
  const lines = region(page).locator(".way"), bold = region(page).locator(".way:not([data-dim])");
  await page.getByRole("button", { name: "GET /search", exact: true }).click();
  await expect(bold).toHaveCount(1); // retrieve is called by the endpoint itself
  const quick = await lines.count();
  await page.getByRole("button", { name: "POST /ask", exact: true }).click();
  await expect(bold).toHaveCount(3); // retriever, nodes, build, ask
  expect(quick).toBeLessThanOrEqual(4);
});

test("on a phone the map comes right after the next step, and a chosen file opens in view", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openDemo(page);
  const top = (await region(page).boundingBox())!.y;
  expect(top).toBeLessThan(700);
  await expect(page.locator(".next")).toHaveCount(1);
  await expect(page.getByRole("heading", { name: "Your islands" })).toHaveCount(1);
  await page.getByRole("button", { name: /^rebuild_index\.py|^scripts\/rebuild_index\.py/ }).click();
  await expect(page.getByRole("heading", { name: "rebuild_index.py" })).toBeInViewport();
});
