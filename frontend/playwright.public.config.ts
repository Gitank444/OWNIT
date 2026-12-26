import { defineConfig } from "@playwright/test";
import base from "./playwright.config";

// The same app as a public website: `npm run e2e:public`
const port = Number(process.env.E2E_PORT ?? 8403);
const out = `test-results/${port}`;

export default defineConfig({
  ...base,
  testDir: "e2e-public",
  outputDir: `${out}/output`,
  use: { ...base.use, baseURL: `http://127.0.0.1:${port}` },
  webServer: {
    command: "node e2e/server.mjs",
    url: `http://127.0.0.1:${port}/api/health`,
    env: { OWNIT_PORT: String(port), OWNIT_DATA_DIR: `${out}/data`, OWNIT_PUBLIC: "1", OWNIT_HOSTS: "127.0.0.1" },
    reuseExistingServer: false,
    timeout: 30_000,
  },
});
