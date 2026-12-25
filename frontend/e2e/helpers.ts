import { expect, type APIRequestContext, type Page } from "@playwright/test";

export async function openDemo(page: Page): Promise<string> {
  await page.goto("/");
  await page.getByRole("button", { name: "Try the demo project" }).click();
  await page.waitForURL(/#\/p\/\w+\/map/);
  await expect(page.getByRole("button", { name: /^app\/rag\/store\.py/ })).toBeVisible();
  return page.url().match(/#\/p\/(\w+)/)![1]!;
}

export async function score(request: APIRequestContext, id: string): Promise<number> {
  const summary = await (await request.get(`/api/projects/${id}`)).json() as { ownership: { score: number } };
  return summary.ownership.score;
}

export async function state(request: APIRequestContext, id: string, node: string): Promise<string> {
  return ((await (await request.get(`/api/projects/${id}/node`, { params: { id: node } })).json()) as { state: string }).state;
}
