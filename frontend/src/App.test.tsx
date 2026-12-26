import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "./App";

const reply = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status }));
afterEach(() => { vi.unstubAllGlobals(); window.location.hash = ""; delete document.documentElement.dataset.public; });

test("the start page explains a bad link", async () => {
  vi.stubGlobal("fetch", vi.fn((_url: string, init?: RequestInit) => init?.method === "POST"
    ? reply({ error: { code: "bad_url", message: "This is not a GitHub link." } }, 400) : reply([])));
  render(<App />);
  expect(screen.getByRole("button", { name: "Draw my map" })).toBeDisabled();
  await userEvent.type(screen.getByLabelText(/GitHub link or folder/), "https://example.com/a");
  await userEvent.click(screen.getByRole("button", { name: "Draw my map" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("This is not a GitHub link.");
});

test("says so when the server is gone", async () => {
  vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new TypeError("failed"))));
  window.location.hash = "#/p/abc/map";
  render(<App />);
  expect(await screen.findByRole("alert")).toHaveTextContent("OwnIt is not answering");
});

const job = (more: object) => ({ id: "j1", state: "running", step: "Linking calls", done: 1, total: 4, project: null, error: null, ...more });
const drawMap = async () => {
  render(<App />);
  await userEvent.type(screen.getByLabelText(/GitHub link or folder/), "/no/folder");
  await userEvent.click(screen.getByRole("button", { name: "Draw my map" }));
};

test("shows the problem when the first answer already says that it failed", async () => {
  vi.stubGlobal("fetch", vi.fn((_url: string, init?: RequestInit) => init?.method === "POST"
    ? reply(job({ state: "failed", error: { code: "no_folder", message: "That folder does not exist." } }), 202) : reply([])));
  await drawMap();
  expect(await screen.findByRole("alert")).toHaveTextContent("That folder does not exist.");
});

test("opens the map when the first answer already says that it is done", async () => {
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => init?.method === "POST" ? reply(job({ state: "done", project: "abc" }), 202)
    : url === "/api/projects" ? reply([]) : reply({ error: { code: "404", message: "Not here." } }, 404)));
  await drawMap();
  await waitFor(() => expect(window.location.hash).toBe("#/p/abc/map"));
});

test("cancel stops the analysis and is not shown as an error", async () => {
  let cancelled = false;
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (url === "/api/jobs/j1/cancel") { cancelled = true; return reply(job({}), 202); }
    if (url === "/api/jobs/j1") return reply(cancelled ? job({ state: "failed", error: { code: "cancelled", message: "You stopped the analysis." } }) : job({}));
    return init?.method === "POST" ? reply(job({}), 202) : reply([]);
  }));
  await drawMap();
  await userEvent.click(await screen.findByRole("button", { name: "Cancel" }));
  await waitFor(() => expect(screen.queryByRole("status")).not.toBeInTheDocument());
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Draw my map" })).toBeEnabled();
});

test("the public website offers only GitHub links", async () => {
  document.documentElement.dataset.public = "";
  const sent: unknown[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (url.endsWith("/map")) return reply({ error: { code: "404", message: "Not here." } }, 404);
    if (init?.method === "POST") { sent.push(JSON.parse(init.body as string)); return reply(job({}), 202); }
    return reply([{ id: "a", name: "Mine", kind: "demo", source: "demo", updated: 1 }]);
  }));
  window.location.hash = "#/traces"; // this page is about your own computer
  render(<App />);
  await userEvent.type(screen.getByLabelText("Link to a public GitHub project"), "you/project");
  await userEvent.click(screen.getByRole("button", { name: "Draw my map" }));
  expect(sent).toEqual([{ kind: "github", source: "you/project" }]);
  expect(await screen.findByText("Mine")).toBeInTheDocument();
  expect(document.body).not.toHaveTextContent(/this computer|folder/);
});
