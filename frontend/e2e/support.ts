import { expect, type Page, type TestInfo } from "@playwright/test";

export const QA = {
  approvedEmail: process.env.QA_APPROVED_EMAIL || "qa.approved@example.com",
  approvedPassword: process.env.QA_APPROVED_PASSWORD || "QA-Student-2026!Secure",
  pendingEmail: process.env.QA_PENDING_EMAIL || "qa.pending@example.com",
  pendingPassword: process.env.QA_PENDING_PASSWORD || "QA-Pending-2026!Secure",
  rootUsername: process.env.QA_ROOT_USERNAME || "qa-root",
  rootPassword: process.env.QA_ROOT_PASSWORD || "QA-Root-2026!Secure",
  backendURL: process.env.QA_BACKEND_URL || "http://127.0.0.1:7788",
};

export async function loginPortal(
  page: Page,
  identifier = QA.approvedEmail,
  password = QA.approvedPassword,
) {
  await page.goto("/login");
  await page.getByLabel("Email və ya tələbə bileti").fill(identifier);
  await page.getByLabel("Şifrə", { exact: true }).fill(password);
  await page.getByRole("button", { name: /Daxil ol/ }).click();
}

export async function loginRoot(page: Page) {
  await page.goto(`${QA.backendURL}/admin/login/?next=/`);
  await page.getByLabel(/Istifadəçi adı:/i).fill(QA.rootUsername);
  await page.getByLabel(/Şifrə:/i).fill(QA.rootPassword);
  await page.getByRole("button", { name: "Daxil ol" }).click();
  await expect(page).toHaveURL(`${QA.backendURL}/`);
}

export function captureRuntimeFailures(page: Page) {
  const failures: string[] = [];
  page.on("pageerror", (error) => failures.push(`pageerror: ${error.message}`));
  page.on("console", (message) => {
    if (message.type() === "error") failures.push(`console: ${message.text()}`);
  });
  page.on("requestfailed", (request) => {
    const error = request.failure()?.errorText || "";
    // Next.js cancels speculative RSC/prefetch requests during intentional
    // full-page navigation. These are browser cancellation signals, not app failures.
    if (/ERR_ABORTED|NS_BINDING_ABORTED/.test(error)) return;
    failures.push(
      `requestfailed: ${request.method()} ${request.url()} ${error}`,
    );
  });
  return failures;
}

export async function assertNoRuntimeFailures(
  failures: string[],
  testInfo: TestInfo,
) {
  if (failures.length) {
    await testInfo.attach("runtime-failures", {
      body: failures.join("\n"),
      contentType: "text/plain",
    });
  }
  expect(failures, failures.join("\n")).toEqual([]);
}

export async function expectPageShell(page: Page) {
  await expect(page.locator("body")).toBeVisible();
  await expect(page.locator("main").first()).toBeVisible();
  const fontFamily = await page.locator("body").evaluate((node) => getComputedStyle(node).fontFamily);
  expect(fontFamily.trim()).not.toBe("");
}
