import { expect, test } from "@playwright/test";
import { openDemo, score, state } from "./helpers";

test("demo: map, watch, break, practice, and ownership moves only by proof", async ({ page, request }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  const id = await openDemo(page);

  // Map: open a file, choose a function.
  await page.getByRole("button", { name: /^app\/rag\/retriever\.py/ }).click();
  await page.getByRole("button", { name: /^retrieve,/ }).click();
  await expect(page.getByRole("heading", { name: "retrieve" })).toBeVisible();
  await expect(page.getByText("app/rag/retriever.py:5")).toBeVisible();
  expect(await score(request, id)).toBe(0);

  // Watch a request to its end with the keyboard.
  await page.getByRole("link", { name: "Watch a request" }).first().click();
  await page.getByLabel("Start at").selectOption("GET /search");
  const step = page.getByRole("slider", { name: "Step" });
  await expect(page.getByText(/^1 \/ \d+$/)).toBeVisible();
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await expect(page.getByRole("heading", { name: "“search” handles the request." })).toBeVisible();
  await step.press("End");
  await expect(page.getByText("That is the whole path.")).toBeVisible();
  expect(await score(request, id)).toBe(0);

  // Break it: the button waits for a prediction, a wrong one proves nothing, a right one does.
  await page.goto(`/#/p/${id}/break?target=${encodeURIComponent("app/rag/retriever.py::retrieve")}`);
  await expect(page.getByRole("button", { name: "Break it" })).toBeDisabled();
  await page.getByRole("checkbox", { name: "POST /ask" }).check();
  await page.getByRole("button", { name: "Break it" }).click();
  await expect(page.getByRole("heading", { name: "You got 5 of 6 right." })).toBeVisible();
  await expect(page.getByText("you missed this")).toBeVisible();
  await page.getByRole("button", { name: "Try this one again" }).click();
  await page.getByRole("checkbox", { name: "POST /ask" }).check();
  await page.getByRole("checkbox", { name: "GET /search" }).check();
  await page.getByRole("button", { name: "Break it" }).click();
  await expect(page.getByRole("heading", { name: "Exactly right." })).toBeVisible();
  await expect(page.getByText(/you saw this answer a moment ago/)).toBeVisible(); // repeating is no proof
  expect(await state(request, id, "app/rag/retriever.py::retrieve")).toBe("seen");

  // After three other questions the same prediction counts.
  for (const other of ["app/rag/store.py::VectorStore.add", "app/rag/store.py::VectorStore.search", "app/rag/store.py::cosine"]) {
    await request.post(`/api/projects/${id}/break`, { data: { target: other, scenario: "crash", prediction: ["none"] } });
  }
  await page.goto(`/#/p/${id}/break`);
  await page.goto(`/#/p/${id}/break?target=${encodeURIComponent("app/rag/retriever.py::retrieve")}`);
  await page.getByRole("checkbox", { name: "POST /ask" }).check();
  await page.getByRole("checkbox", { name: "GET /search" }).check();
  await page.getByRole("button", { name: "Break it" }).click();
  await expect(page.getByText(/moved from seen to practised/)).toBeVisible();
  expect(await score(request, id)).toBe(0); // one kind of proof is not enough

  // Practice the same function: a second kind of correct answer owns it.
  await page.goto(`/#/p/${id}/practice?node=${encodeURIComponent("app/rag/retriever.py::retrieve")}`);
  await expect(page.getByText("Question 1 of")).toBeVisible();
  const question = page.getByRole("heading", { name: /call directly/ });
  await expect(question).toBeVisible();
  await page.getByLabel(/VectorStore\.search/).check();
  await page.getByRole("button", { name: "Check my answer" }).click();
  await expect(page.getByRole("heading", { name: "Correct" })).toBeVisible();
  await expect(page.getByText(/to owned/)).toBeVisible();
  const after = await score(request, id);
  expect(after).toBeGreaterThan(0);
  await expect(page.getByRole("img", { name: new RegExp(`Ownership ${after} percent`) })).toBeVisible();
  expect(errors).toEqual([]);
});
