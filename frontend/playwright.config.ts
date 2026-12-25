import { defineConfig } from "@playwright/test";

const port = Number(process.env.E2E_PORT ?? 8399); // two runs at the same time need two ports
const out = `test-results/${port}`;

export default defineConfig({
  testDir: "e2e",
  workers: 1, // one server, one database
  timeout: 45_000,
  outputDir: `${out}/output`,
  reporter: [["list"]],
  use: { baseURL: `http://127.0.0.1:${port}`, viewport: { width: 1440, height: 900 }, trace: "retain-on-failure" },
  webServer: {
    command: `node e2e/server.mjs`,
    url: `http://127.0.0.1:${port}/api/health`,
    env: { OWNIT_PORT: String(port), OWNIT_DATA_DIR: `${out}/data`, OWNIT_LLM: "off" },
    reuseExistingServer: false,
    timeout: 30_000,
  },
});
