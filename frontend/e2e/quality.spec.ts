import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { openDemo } from "./helpers";

const target = encodeURIComponent("app/rag/retriever.py::retrieve");
const SCREENS = ["map", `map?node=${target}`, "flow", "break", `break?target=${target}`, "practice", "learn", "interview", "report"];

for (const theme of ["light", "dark"] as const) {
  test(`every screen passes the accessibility rules (${theme})`, async ({ page }) => {
    test.setTimeout(150_000); // eleven screens, and the rule check is slow on a busy computer
    await page.emulateMedia({ colorScheme: theme, reducedMotion: "reduce" });
    const id = await openDemo(page);
    const found: string[] = [];
    for (const path of ["#/", "#/traces", ...SCREENS.map((s) => `#/p/${id}/${s}`)]) {
      await page.goto(`/${path}`);
      await expect(page.getByRole("heading").first()).toBeVisible();
      await expect(page.getByText(/^(Loading|Opening your map|Writing your report)…$/)).toHaveCount(0);
      const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
      found.push(...result.violations.map((v) => `${path}: ${v.id} ${v.nodes.map((n) => `${n.target.join(" ")} ${n.any[0]?.message ?? ""}`).slice(0, 3).join(" | ")}`));
    }
    expect(found).toEqual([]);
  });
}

test("nothing is wider than the window at 1024 and 390 px", async ({ page }) => {
  const id = await openDemo(page);
  const wide: string[] = [];
  for (const width of [1024, 390]) {
    await page.setViewportSize({ width, height: 844 });
    for (const path of ["#/", ...SCREENS.map((s) => `#/p/${id}/${s}`)]) {
      await page.goto(`/${path}`);
      await expect(page.getByRole("heading").first()).toBeVisible();
      const extra = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      if (extra > 0) wide.push(`${path} at ${width}: ${extra}`);
    }
  }
  expect(wide).toEqual([]);
});

test("very long names in a project do not make a phone page wider", async ({ page }) => {
  const long = (word: string) => `${word}_favourite_articles_repository_connection_for_the_current_user`;
  const folder = resolve("test-results/long-names");
  mkdirSync(folder, { recursive: true });
  const names = ["load", "check", "count", "store"].map(long);
  writeFileSync(`${folder}/main.py`, `from fastapi import FastAPI\n\napp = FastAPI()\n\n\n${names.map((n, i) => `def ${n}(kind):\n    found = ${i === 0 ? "[kind]" : `${names[i - 1]}(kind)`}\n    return found\n\n\n@app.get("/${n}")\ndef get_${n}(kind: int):\n    return ${n}(kind)\n\n\n`).join("")}`);
  await page.goto("/");
  await page.getByLabel(/GitHub link or folder/i).fill(folder);
  await page.getByRole("button", { name: "Draw my map" }).click();
  await page.waitForURL(/#\/p\/\w+\/map/);
  const id = page.url().match(/#\/p\/(\w+)/)![1]!;
  await page.setViewportSize({ width: 390, height: 844 });
  const wide: string[] = [];
  for (const screen of ["map", "flow", "break", `break?target=${encodeURIComponent(`main.py::${names[0]}`)}`, "practice", "learn", "interview", "report"]) {
    await page.goto(`/#/p/${id}/${screen}`);
    await expect(page.getByRole("heading").first()).toBeVisible();
    if (screen === "practice") await expect(page.getByText(/Question 1 of/)).toBeVisible();
    const extra = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (extra > 0) wide.push(`${screen}: ${extra}`);
  }
  expect(wide).toEqual([]);
});

test("break it works with the keyboard only", async ({ page }) => {
  const id = await openDemo(page);
  await page.goto(`/#/p/${id}/break?target=${target}`);
  const box = page.getByRole("checkbox", { name: "POST /ask" });
  await expect(box).toBeVisible();
  for (let i = 0; i < 60 && !(await box.evaluate((e) => e === document.activeElement)); i++) await page.keyboard.press("Tab");
  await page.keyboard.press("Space");
  await expect(box).toBeChecked();
  const button = page.getByRole("button", { name: "Break it" });
  for (let i = 0; i < 30 && !(await button.evaluate((e) => e === document.activeElement)); i++) await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: /right/ }).first()).toBeVisible();
});
