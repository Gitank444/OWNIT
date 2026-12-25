import { defineConfig } from "@playwright/test";

const port = 8399;
export const DATA = "test-results/data";

export default defineConfig({
  testDir: "e2e",
  workers: 1, // one server, one database
  timeout: 45_000,
  outputDir: "test-results/output",
  reporter: [["list"]],
  use: { baseURL: `http://127.0.0.1:${port}`, viewport: { width: 1440, height: 900 }, trace: "retain-on-failure" },
  webServer: {
    command: `node e2e/server.mjs`,
    url: `http://127.0.0.1:${port}/api/health`,
    env: { OWNIT_PORT: String(port), OWNIT_DATA_DIR: DATA, OWNIT_LLM: "off" },
    reuseExistingServer: false,
    timeout: 30_000,
  },
});
