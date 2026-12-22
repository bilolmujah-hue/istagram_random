import { defineConfig } from "@playwright/test";

const base = "http://127.0.0.1:8123";
export default defineConfig({
  testDir: "e2e", timeout: 50_000, workers: 1, reporter: "list",
  use: { launchOptions: { args: ["--use-angle=d3d11", "--ignore-gpu-blocklist"] }, baseURL: base, viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, hasTouch: true, isMobile: true, trace: "retain-on-failure" },
  webServer: {
    command: "..\\.venv\\Scripts\\python -X utf8 e2e/server.py", url: `${base}/health`, reuseExistingServer: false, timeout: 40_000,
  },
});
