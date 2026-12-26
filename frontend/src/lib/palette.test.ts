import { readFileSync } from "node:fs";
import { expect, test } from "vitest";
import { HUES } from "./palette";

const css = readFileSync("src/styles.css", "utf-8");
const read = (block: string) => new Map([...block.matchAll(/--([\w-]+): (#[0-9a-f]{6});/g)].map((m) => [m[1]!, m[2]!]));
const light = read(css.slice(css.indexOf(":root {"), css.indexOf('[data-theme="dark"]')));
const dark = new Map([...light, ...read(css.slice(css.indexOf('[data-theme="dark"]'), css.indexOf("/* Everything inside")))]);

const luminance = (hex: string) => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
};
const contrast = (a: string, b: string) => {
  const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p);
  return (x! + 0.05) / (y! + 0.05);
};

const TEXT = [
  ["ink", "card"], ["ink", "sea"], ["ink", "shallow"], ["ink", "quiet"], ["muted", "card"], ["muted", "quiet"], ["muted", "sea"], ["muted", "shore"], ["go-ink", "go"],
  ["go-button-ink", "go-button"], ["fail", "card"], ["ink", "fail-soft"], ["on", "fail"], ["card", "ink"],
  ...HUES.flatMap((h) => [["on", h], ["ink", `${h}-t`], ["muted", `${h}-t`], [h, "card"]]),
];

test.each([["light", light], ["dark", dark]] as const)("text can be read in the %s theme", (_name, theme) => {
  const weak = TEXT.map(([a, b]) => [`${a} on ${b}`, contrast(theme.get(a!)!, theme.get(b!)!)] as const).filter(([, c]) => c < 4.5);
  expect(weak).toEqual([]);
  // Outlines of controls and islands
  const faint = [["edge", "card"], ...HUES.map((h) => [h, `${h}-t`])].map(([a, b]) => [`${a} on ${b}`, contrast(theme.get(a!)!, theme.get(b!)!)] as const).filter(([, c]) => c < 3);
  expect(faint).toEqual([]);
});

test("components use no loose colour values", () => {
  const files = import.meta.glob("../**/*.tsx", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
  const loose = Object.entries(files).flatMap(([name, text]) => [...text.matchAll(/#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b|rgba?\(/g)].map((m) => `${name}: ${m[0]}`));
  expect(loose).toEqual([]);
});
