import { defineConfig, devices } from "@playwright/test";

const portalURL = process.env.QA_PORTAL_URL || "http://127.0.0.1:3100";

export default defineConfig({
  testDir: "./e2e",
  outputDir: "qa-artifacts/test-results",
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 2 : 0,
  timeout: 35_000,
  expect: { timeout: 8_000 },
  reporter: [
    ["list"],
    ["json", { outputFile: "qa-artifacts/results.json" }],
    ["html", { outputFolder: "qa-artifacts/playwright-report", open: "never" }],
  ],
  use: {
    baseURL: portalURL,
    locale: "az-AZ",
    timezoneId: "Asia/Baku",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
  },
  projects: [
    {
      name: "chromium-desktop",
      grepInvert: /@mobile/,
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 1000 } },
    },
    {
      name: "firefox-desktop",
      grep: /@cross-browser/,
      use: { ...devices["Desktop Firefox"], viewport: { width: 1440, height: 1000 } },
    },
    {
      name: "chromium-mobile",
      grep: /@mobile/,
      use: { ...devices["Pixel 7"] },
    },
  ],
});
