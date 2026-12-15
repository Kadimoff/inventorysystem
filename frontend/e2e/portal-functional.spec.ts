import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import {
  createProgram,
  createSurvey,
  deleteProgram,
  deleteSurvey,
  expect,
  loginPortal,
  openOperator,
  test,
} from "./support";

test.beforeEach(async ({ page }) => {
  await loginPortal(page);
  await expect(page).toHaveURL(/\/portal\/dashboard/);
});

/** Wait until no skeleton/loading block is left, so error checks see the settled page. */
async function settled(page: Page) {
  await expect(page.locator('[aria-busy="true"]')).toHaveCount(0);
}

test("all portal routes load their primary surface", async ({ page }) => {
  test.slow(); // ten full page loads against `next dev`
  const routes: Array<[string, string | RegExp]> = [
    // the dashboard greets the student by first name ("Salam, Ayla"); "İcmal" is its fallback title
    ["/portal/dashboard", /^(Salam, \S+|İcmal)$/],
    ["/portal/applications", "Müraciətlər"],
    ["/portal/teams", "Komandalar"],
    ["/portal/ideas", "İdeyalar"],
    ["/portal/resources", "Avadanlıq sorğuları"],
    ["/portal/programs", "Proqramlar"],
    ["/portal/surveys", "Sorğular"],
    ["/portal/notifications", "Bildirişlər"],
    ["/portal/profile", "Profil"],
    ["/portal/account", "Hesab təhlükəsizliyi"],
  ];
  for (const [route, heading] of routes) {
    // a fresh tab per route (same signed-in context) keeps one dev-mode renderer from
    // growing across ten loads; on a low-memory machine earlyoom kills it ("Page crashed")
    const tab = await page.context().newPage();
    await tab.goto(route);
    await expect(
      tab.getByRole("heading", { level: 1, name: heading, exact: true }),
      route,
    ).toBeVisible();
    await settled(tab);
    // PageError / FormError render as stop-toned notices
    await expect(tab.locator('.notice[data-tone="stop"]'), route).toHaveCount(0);
    await tab.close();
  }
});

test("team detail and team request flows work", async ({ page }) => {
  await page.goto("/portal/teams");
  await page.getByRole("region", { name: /Mənim komandalarım/ }).getByRole("link", { name: /QA Orbit Team/ }).click();
  await expect(page.getByRole("heading", { level: 1, name: "QA Orbit Team" })).toBeVisible();
  await expect(
    page.getByRole("region", { name: /Təhvil verilən cihazlar/ }).getByText("QA Test Laptop"),
  ).toBeVisible();

  const name = `QA Request ${Date.now()}`;
  await page.goto("/portal/teams?request=1");
  const form = page.getByRole("region", { name: "Yeni komanda sorğusu" });
  await form.getByLabel("Komandanın adı").fill(name);
  await form.getByLabel(/Startap adı/).fill("Requested Startup");
  await form.getByLabel("Komanda haqqında").fill("Playwright team request audit");
  await form.getByRole("button", { name: "Sorğunu göndər" }).click();
  await expect(page.getByRole("heading", { name: "Yeni komanda sorğusu" })).toHaveCount(0);
  await expect(page.getByRole("status").filter({ hasText: "Komanda sorğusu göndərildi" })).toBeVisible();
  await expect(page.getByRole("region", { name: /Komanda sorğularım/ }).getByText(name)).toBeVisible();
});

test("idea draft can be created and submitted", async ({ page }) => {
  const title = `QA Idea ${Date.now()}`;
  await page.goto("/portal/ideas");
  await page.getByRole("button", { name: /Yeni ideya/ }).click();
  const form = page.getByRole("region", { name: "Yeni ideya qaralaması" });
  await form.getByLabel("Başlıq").fill(title);
  await form.getByLabel(/Komanda/).selectOption({ label: "QA Orbit Team" });
  await form.getByLabel(/Qısa təsvir/).fill("E2E-created idea");
  await form.getByLabel("Problem", { exact: true }).fill("Manual regressions are slow");
  await form.getByLabel("Həll", { exact: true }).fill("Automated audit map");
  await form.getByLabel(/Hədəf auditoriya/).fill("QA users");
  await form.getByLabel(/Dəyər təklifi/).fill("Repeatable evidence");
  await form.getByLabel(/Teqlər/).fill("qa,e2e");
  await form.getByRole("button", { name: "Qaralamanı saxla" }).click();
  await expect(page.getByRole("status").filter({ hasText: "İdeya qaralaması saxlanıldı" })).toBeVisible();

  const row = page.getByRole("region", { name: /Mənim və komandamın ideyaları/ })
    .getByRole("listitem")
    .filter({ hasText: title });
  await expect(row).toBeVisible();
  await expect(row.locator(".c-status .tag")).toHaveText("Qaralama");
  await row.getByRole("button", { name: /Validasiyaya göndər/ }).click();
  await expect(page.getByRole("status").filter({ hasText: "İdeya validasiyaya göndərildi" })).toBeVisible();
  await expect(row.locator(".c-status .tag")).toHaveText("Validasiya");
  await expect(row.getByRole("button", { name: /Validasiyaya göndər/ })).toHaveCount(0);
});

test("inventory device tracking mode is represented as a device", async ({ page }) => {
  await page.goto("/portal/resources");
  await page.getByRole("searchbox", { name: "Kataloqda axtar" }).fill("QA-LAPTOP-001");
  const product = page.locator(".catalog-table").getByRole("listitem").filter({ hasText: "QA Test Laptop" });
  await expect(product).toBeVisible();
  await expect(product.locator(".c-name .row-sub")).toHaveText(/· Cihaz$/);
});

test("inventory product request can be submitted", async ({ page }) => {
  await page.goto("/portal/resources");
  await page.getByRole("searchbox", { name: "Kataloqda axtar" }).fill("QA-LAPTOP-001");
  const product = page.locator(".catalog-table").getByRole("listitem").filter({ hasText: "QA Test Laptop" });
  await expect(product).toBeVisible();
  await product.getByRole("button", { name: "QA Test Laptop: artır" }).click();
  await expect(product.getByRole("status", { name: "QA Test Laptop: seçilən miqdar" })).toHaveText("1");

  const sheet = page.getByRole("region", { name: "Sorğu", exact: true });
  await expect(sheet.getByRole("list", { name: "Seçilmiş məhsullar" })).toContainText("QA Test Laptop");
  await sheet.getByRole("radio", { name: /Qısa müddət/ }).check();
  await sheet.getByLabel(/Komanda/).selectOption({ label: "QA Orbit Team" });
  await sheet.getByLabel("Nə üçün lazımdır").fill("Functional QA resource request");
  await sheet.getByRole("button", { name: "Sorğunu göndər" }).click();

  const sent = page.getByRole("status").filter({ hasText: /^Sorğu #\d+ göndərildi/ });
  await expect(sent).toBeVisible();
  const id = (await sent.textContent())?.match(/#(\d+)/)?.[1];
  expect(id).toBeTruthy();
  await expect(page.getByRole("tab", { name: /Sorğularım/ })).toHaveAttribute("aria-selected", "true");
  await expect(
    page.getByRole("tabpanel").getByRole("listitem").filter({
      has: page.locator(".c-ref", { hasText: new RegExp(`^#${id}$`) }),
    }),
  ).toContainText("QA Test Laptop × 1");
});

test("program draft can be created and withdrawn", async ({ page, browser }) => {
  test.slow(); // drives the operator panel and the portal
  // A student can apply to a program only once and a withdrawal is final, so the
  // seeded program cannot be reused across runs: work on a program made for this run.
  const name = `E2E Proqram ${Date.now()}`;
  const operator = await openOperator(browser);
  const programId = await createProgram(operator.page, name);
  try {
    await page.goto("/portal/programs");
    const program = page.getByRole("region", { name: /Qəbulu açıq proqramlar/ })
      .getByRole("listitem")
      .filter({ hasText: name });
    await program.getByRole("button", { name: new RegExp(`^Müraciət et\\s*:\\s*${name}$`) }).click();
    await expect(page).toHaveURL(/\/portal\/programs\/applications\/\d+$/);
    await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
    await expect(page.locator(".portal-head .tag")).toHaveText("Qaralama");

    const motivation = page.getByLabel(/Motivasiya/);
    const summary = page.getByLabel("İcraçı xülasəsi");
    await expect(motivation).toBeEnabled();
    await expect(summary).toBeEnabled();
    await motivation.fill("QA automation motivation");
    await summary.fill("Audit executable summary");
    await page.getByRole("button", { name: /Qaralamanı saxla/ }).click();
    await expect(page.getByRole("status").filter({ hasText: /^Saxlanıldı · / })).toBeVisible();

    await page.getByRole("button", { name: /Geri çək/ }).click();
    await page.getByRole("button", { name: "Bəli, geri çək" }).click();
    await expect(page.getByRole("status").filter({ hasText: "Müraciət geri çəkildi" })).toBeVisible();
    await expect(page.locator(".portal-head .tag")).toHaveText("Geri çəkildi");
    // a withdrawn application is no longer editable or withdrawable
    await expect(page.getByLabel("İcraçı xülasəsi")).toHaveCount(0);
    await expect(page.getByRole("button", { name: /Geri çək/ })).toHaveCount(0);
  } finally {
    await deleteProgram(operator.page, programId);
    await operator.close();
  }
});

test("survey, notification, profile, skills and PDF flows work", async ({ page, browser }) => {
  test.slow(); // drives the operator panel and five portal flows
  // A survey can be answered only once, so each run answers a survey made for it.
  const title = `E2E Sorğu ${Date.now()}`;
  const operator = await openOperator(browser);
  const surveyId = await createSurvey(operator.page, title, [
    { text: "QA təcrübənizi təsvir edin", type: "textarea", required: true },
    { text: "Qiymətləndirmə", type: "rating", required: true },
    { text: "Əsas kanal", type: "radio", required: true, choices: ["Portal", "Email"] },
    { text: "İstifadə sayı", type: "number", required: false },
  ]);
  try {
    await page.goto("/portal/surveys");
    await page.getByRole("region", { name: /Cavab gözləyən/ }).getByRole("link", { name: new RegExp(title) }).click();
    await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
    await page.getByLabel(/QA təcrübənizi təsvir edin/).fill("Audit response");
    await page.getByRole("group", { name: /Qiymətləndirmə/ }).getByRole("radio", { name: "5" }).check();
    await page.getByRole("group", { name: /Əsas kanal/ }).getByRole("radio", { name: "Portal" }).check();
    await page.getByLabel(/İstifadə sayı/).fill("3");
    await page.getByRole("button", { name: "Cavabları göndər" }).click();
    await expect(page.getByRole("status").filter({ hasText: "Cavabınız qeydə alındı" })).toBeVisible();
    await page.goto("/portal/surveys");
    await expect(
      page.getByRole("region", { name: /Cavablandırılmış/ }).getByRole("link", { name: new RegExp(title) }),
    ).toBeVisible();
  } finally {
    await deleteSurvey(operator.page, surveyId);
    await operator.close();
  }

  await page.goto("/portal/notifications");
  const markAll = page.getByRole("button", { name: "Hamısını oxunmuş et" });
  const lead = page.locator(".portal-head p");
  await expect(lead).toHaveText(/oxunmamış bildiriş var\.|Bütün bildirişlər oxunub\./);
  // the button is disabled when there is nothing unread
  if (await markAll.isEnabled()) await markAll.click();
  await expect(lead).toHaveText("Bütün bildirişlər oxunub.");
  await expect(markAll).toBeDisabled();
  await expect(page.locator('.note-row[data-unread="true"]')).toHaveCount(0);

  await page.goto("/portal/profile");
  await page.getByLabel("Telefon").fill("+994509998877");
  await page.getByLabel(/Haqqımda/).fill("Updated by the functional audit");
  await page.getByRole("button", { name: "Profili saxla" }).click();
  await expect(page.getByText("Profil yeniləndi.")).toBeVisible();

  const skills = page.getByRole("region", { name: /Bacarıqlar/ });
  await skills.getByRole("button", { name: /Əlavə et/ }).click();
  await skills.getByRole("textbox", { name: /^Bacarıq \d+$/ }).last().fill("Playwright");
  await skills.getByRole("combobox", { name: /^Bacarıq \d+: səviyyə$/ }).last().selectOption("ADVANCED");
  await skills.getByRole("button", { name: "Bacarıqları saxla" }).click();
  await expect(skills.getByText("Saxlanıldı.")).toBeVisible();
  await page.reload();
  const saved = page.getByRole("region", { name: /Bacarıqlar/ });
  const skillValues = () =>
    saved.getByRole("textbox", { name: /^Bacarıq \d+$/ }).evaluateAll((inputs) =>
      inputs.map((input) => (input as HTMLInputElement).value),
    );
  await expect.poll(skillValues, { message: "the saved skill survives a reload" }).toContain("Playwright");
  const added = (await skillValues()).lastIndexOf("Playwright") + 1;
  await expect(saved.getByRole("combobox", { name: `Bacarıq ${added}: səviyyə` })).toHaveValue("ADVANCED");
  // leave the profile as it was
  await saved.getByRole("button", { name: `Bacarıq ${added}: sil` }).click();
  await saved.getByRole("button", { name: "Bacarıqları saxla" }).click();
  await expect(saved.getByText("Saxlanıldı.")).toBeVisible();

  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "PDF kimi endir" }).click();
  const file = await download;
  expect(file.suggestedFilename()).toMatch(/\.pdf$/);
});

test("portal dashboard has no serious automated accessibility violations", async ({ page }) => {
  await page.goto("/portal/dashboard");
  const results = await new AxeBuilder({ page }).disableRules(["color-contrast"]).analyze();
  const serious = results.violations.filter((item) => ["serious", "critical"].includes(item.impact || ""));
  expect(serious).toEqual([]);
});
