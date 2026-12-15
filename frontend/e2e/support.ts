import {
  test as base,
  expect,
  request as apiRequest,
  type Browser,
  type Page,
  type TestInfo,
} from "@playwright/test";

export const QA = {
  approvedEmail: process.env.QA_APPROVED_EMAIL || "qa.approved@example.com",
  approvedPassword: process.env.QA_APPROVED_PASSWORD || "QA-Student-2026!Secure",
  pendingEmail: process.env.QA_PENDING_EMAIL || "qa.pending@example.com",
  pendingPassword: process.env.QA_PENDING_PASSWORD || "QA-Pending-2026!Secure",
  rootUsername: process.env.QA_ROOT_USERNAME || "qa-root",
  rootPassword: process.env.QA_ROOT_PASSWORD || "QA-Root-2026!Secure",
  backendURL: process.env.QA_BACKEND_URL || "http://127.0.0.1:7788",
};

/**
 * The API allows API_RATE_LIMIT_PER_MINUTE (120 in dev) requests per client IP in a
 * fixed 60 s window, and JWT portal traffic is counted per IP, so every test shares
 * one bucket. A test that starts with too little budget left gets 429s mid-flow
 * ("Sorğu limiti aşıldı"). Before each test, wait until the bucket has room for it.
 */
export const API_BUDGET_PER_TEST = 75;

export async function waitForApiBudget(needed = API_BUDGET_PER_TEST) {
  const api = await apiRequest.newContext({ baseURL: QA.backendURL });
  try {
    const giveUp = Date.now() + 75_000;
    for (;;) {
      let remaining: number | undefined;
      try {
        const header = (await api.get("/api/v2/health/")).headers()["x-ratelimit-remaining"];
        // no header: limiting is off
        remaining = header === undefined ? Infinity : Number(header);
      } catch {
        // backend briefly unreachable (e.g. runserver reloading): keep polling
      }
      if ((remaining !== undefined && remaining >= needed) || Date.now() > giveUp) return;
      await new Promise((resolve) => setTimeout(resolve, remaining === undefined ? 2_000 : 5_000));
    }
  } finally {
    await api.dispose();
  }
}

/** Playwright `test` with the API-budget wait applied before every test. */
export const test = base.extend<{ apiBudget: void }>({
  apiBudget: [
    async ({}, use) => {
      await waitForApiBudget();
      await use();
    },
    { auto: true, timeout: 90_000 },
  ],
});

export { expect };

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

/**
 * qa-root signed in to the Django operator panel in its own browser context.
 * Student and operator sessions both set cookies on `localhost`, so they are
 * kept in separate contexts to never overwrite each other.
 */
export async function openOperator(browser: Browser) {
  const context = await browser.newContext({ locale: "az-AZ", timezoneId: "Asia/Baku" });
  const page = await context.newPage();
  await loginRoot(page);
  return { page, close: () => context.close() };
}

/** Creates an active incubation program (no deadline) through the operator form; returns its id. */
export async function createProgram(operator: Page, name: string) {
  await operator.goto(`${QA.backendURL}/programs/new/`);
  const form = operator.locator("form.form-modern");
  await form.locator('[name="name"]').fill(name);
  await form.locator('[name="summary"]').fill("E2E testi üçün müvəqqəti proqram.");
  await form.locator('[name="status"]').selectOption("active");
  await form.getByRole("button", { name: "Yadda saxla" }).click();
  await expect(operator).toHaveURL(/\/programs\/\d+\/$/);
  return Number(new URL(operator.url()).pathname.split("/")[2]);
}

export async function deleteProgram(operator: Page, id: number) {
  await operator.goto(`${QA.backendURL}/programs/${id}/delete/`);
  await operator.getByRole("button", { name: "Sil", exact: true }).click();
  await expect(operator).toHaveURL(/\/programs\/\?status=deleted/);
}

export type SurveyQuestionSeed = {
  text: string;
  type: "text" | "textarea" | "radio" | "checkbox" | "number" | "rating";
  required: boolean;
  choices?: string[];
};

/** Creates an active survey (open to every student) through the operator builder; returns its id. */
export async function createSurvey(operator: Page, title: string, questions: SurveyQuestionSeed[]) {
  await operator.goto(`${QA.backendURL}/surveys/new/`);
  const form = operator.locator("#survey-form");
  await form.locator('[name="title"]').fill(title);
  await form.locator('[name="status"]').selectOption("active");
  for (const [index, question] of questions.entries()) {
    await form.getByRole("button", { name: /Sual əlavə et/ }).click();
    await form.locator(`[name="q_${index}_text"]`).fill(question.text);
    await form.locator(`[name="q_${index}_type"]`).selectOption(question.type);
    await form.locator(`[name="q_${index}_required"]`).setChecked(question.required);
    if (question.choices?.length)
      await form.locator(`[name="q_${index}_choices"]`).fill(question.choices.join("\n"));
  }
  await form.getByRole("button", { name: "Yadda saxla" }).click();
  await expect(operator).toHaveURL(/\/surveys\/\d+\/$/);
  return Number(new URL(operator.url()).pathname.split("/")[2]);
}

export async function deleteSurvey(operator: Page, id: number) {
  await operator.goto(`${QA.backendURL}/surveys/${id}/delete/`);
  await operator.getByRole("button", { name: "Sil", exact: true }).click();
  await expect(operator).toHaveURL(/\/surveys\/\?status=deleted/);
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
