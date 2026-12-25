import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "./App";

const reply = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status }));
afterEach(() => { vi.unstubAllGlobals(); window.location.hash = ""; });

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
