import { expect, test } from "@playwright/test";
import { openDemo } from "../e2e/helpers";

test("each visitor has their own maps, and keeps them after a reload", async ({ browser, page }) => {
  const problems: string[] = [];
  page.on("pageerror", (e) => problems.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") problems.push(m.text()); });
  const id = await openDemo(page);
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Your maps" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("link", { name: "Campus Q&A (demo)" })).toBeVisible();
  expect(problems).toEqual([]);

  const stranger = await (await browser.newContext()).newPage();
  await stranger.goto("/");
  await expect(stranger.getByRole("button", { name: "Try the demo project" })).toBeVisible();
  await expect(stranger.getByRole("heading", { name: "Your maps" })).toHaveCount(0);
  await stranger.goto(`/#/p/${id}/map`);
  await expect(stranger.getByRole("alert")).toContainText("not here any more");
});

test("the pages say nothing that is only true at home", async ({ page }) => {
  const id = await openDemo(page);
  for (const screen of ["", `p/${id}/map`, `p/${id}/flow`, `p/${id}/break`, `p/${id}/practice`, `p/${id}/learn`, `p/${id}/interview`, `p/${id}/report`]) {
    await page.goto(`/#/${screen}`);
    await expect(page.getByRole("heading").first()).toBeVisible();
    await expect(page.locator("body")).not.toContainText(/this computer|start window|AI key|your own computer|full path/i);
    await expect(page.getByRole("alert")).toHaveCount(0);
  }
  await page.goto("/");
  await page.getByLabel("Link to a public GitHub project").fill("C:\\Windows");
  await page.getByRole("button", { name: "Draw my map" }).click();
  await expect(page.getByRole("alert")).toContainText("https://github.com/owner/repo");
});
