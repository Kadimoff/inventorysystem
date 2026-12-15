import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { loginPortal } from "./support";

test.beforeEach(async ({ page }) => {
  await loginPortal(page);
  await expect(page).toHaveURL(/\/portal\/dashboard/);
});

test("all portal routes load their primary surface", async ({ page }) => {
  const routes: Array<[string, string]> = [
    ["/portal/dashboard", "İcmal"],
    ["/portal/teams", "Komandalar"],
    ["/portal/ideas", "İdeyalar"],
    ["/portal/resources", "Məhsullar"],
    ["/portal/programs", "Proqramlar"],
    ["/portal/surveys", "Sorğular"],
    ["/portal/notifications", "Bildirişlər"],
    ["/portal/profile", "Profil"],
    ["/portal/account", "Hesab təhlükəsizliyi"],
  ];
  for (const [route, heading] of routes) {
    await page.goto(route);
    await expect(page.getByRole("heading", { name: heading, exact: true }).first()).toBeVisible();
    await expect(page.locator(".error")).toHaveCount(0);
  }
});

test("team detail and team request flows work", async ({ page }) => {
  await page.goto("/portal/teams");
  await page.getByRole("link", { name: /QA Orbit Team/ }).click();
  await expect(page.getByRole("heading", { name: "QA Orbit Team" })).toBeVisible();
  await expect(page.getByText("QA Test Laptop")).toBeVisible();
  await page.goto("/portal/teams?request=1");
  const form = page.locator("form.modal");
  await form.locator('[name="name"]').fill(`QA Request ${Date.now()}`);
  await form.locator('[name="startup_names"]').fill("Requested Startup");
  await form.locator('[name="description"]').fill("Playwright team request audit");
  await page.getByRole("button", { name: "Sorğunu göndər" }).click();
  await expect(page.getByRole("heading", { name: "Yeni komanda sorğusu" })).toHaveCount(0);
});

test("idea draft can be created and submitted", async ({ page }) => {
  const title = `QA Idea ${Date.now()}`;
  await page.goto("/portal/ideas");
  await page.getByRole("button", { name: /Yeni ideya/ }).click();
  const form = page.locator("form.modal");
  await form.locator('[name="title"]').fill(title);
  await form.locator('[name="team_id"]').selectOption({ label: "QA Orbit Team" });
  await form.locator('[name="description"]').fill("E2E-created idea");
  await form.locator('[name="problem"]').fill("Manual regressions are slow");
  await form.locator('[name="solution"]').fill("Automated audit map");
  await form.locator('[name="target_audience"]').fill("QA users");
  await form.locator('[name="value_proposition"]').fill("Repeatable evidence");
  await form.locator('[name="tags"]').fill("qa,e2e");
  await page.getByRole("button", { name: "Qaralamanı saxla" }).click();
  const card = page.locator("article").filter({ hasText: title });
  await expect(card).toBeVisible();
  await card.getByRole("button", { name: /Təqdim et/ }).click();
  await expect(card.getByText("VALIDATION")).toBeVisible();
});

test("inventory device tracking mode is represented as a device", async ({ page }) => {
  await page.goto("/portal/resources");
  await page.getByPlaceholder("Ad, SKU və ya i-00001...").fill("QA-LAPTOP-001");
  const product = page.locator("article").filter({ hasText: "QA Test Laptop" });
  await expect(product).toBeVisible();
  await expect(product.locator("p")).toHaveText(/· Cihaz$/);
});

test("inventory product request can be submitted", async ({ page }) => {
  await page.goto("/portal/resources");
  await page.getByPlaceholder("Ad, SKU və ya i-00001...").fill("QA-LAPTOP-001");
  const product = page.locator("article").filter({ hasText: "QA Test Laptop" });
  await expect(product).toBeVisible();
  await product.getByRole("button", { name: "Artır" }).click();
  await page.getByRole("button", { name: /Sorğu \(1\)/ }).click();
  const form = page.locator("form.modal");
  await form.locator('[name="requested_duration"]').selectOption("SHORT");
  await form.locator('[name="team_id"]').selectOption({ label: "QA Orbit Team" });
  await form.locator('[name="justification"]').fill("Functional QA resource request");
  await page.getByRole("button", { name: "Root təsdiqinə göndər" }).click();
  await expect(page.getByText(/Sorğu #/).first()).toBeVisible();
});

test("program draft can be created and withdrawn", async ({ page }) => {
  await page.goto("/portal/programs");
  const program = page.locator("article").filter({ hasText: "QA Incubation 2026" });
  await program.getByRole("button", { name: /Müraciət yarat/ }).click();
  await expect(page.getByRole("heading", { name: "QA Incubation 2026" })).toBeVisible();
  const motivation = page.locator('[name="motivation"]');
  const summary = page.locator('[name="executive_summary"]');
  await expect(motivation).toBeEnabled();
  await expect(summary).toBeEnabled();
  await motivation.fill("QA automation motivation");
  await summary.fill("Audit executable summary");
  await page.getByRole("button", { name: /Qaralamanı saxla/ }).click();
  await expect(page.getByText("Qaralama yadda saxlanıldı.")).toBeVisible();
  await page.getByRole("button", { name: /Geri çək/ }).click();
  await expect(page).toHaveURL(/\/portal\/programs$/);
});

test("survey, notification, profile, skills and PDF flows work", async ({ page }) => {
  await page.goto("/portal/surveys");
  await page.getByRole("link", { name: /QA Portal Sorğusu/ }).click();
  await page.locator("fieldset").filter({ hasText: "QA təcrübənizi təsvir edin" }).locator("textarea").fill("Audit response");
  await page.getByLabel("5").check();
  await page.getByLabel("Portal").check();
  await page.locator("fieldset").filter({ hasText: "İstifadə sayı" }).locator('input[type="number"]').fill("3");
  await page.getByRole("button", { name: "Cavabları göndər" }).click();
  await expect(page.getByRole("heading", { name: "Təşəkkür edirik" })).toBeVisible();

  await page.goto("/portal/notifications");
  await page.getByRole("button", { name: "Hamısını oxunmuş et" }).click();
  await expect(page.locator(".notification.unread")).toHaveCount(0);

  await page.goto("/portal/profile");
  await page.locator('[name="phone"]').fill("+994509998877");
  await page.locator('[name="bio"]').fill("Updated by the functional audit");
  await page.getByRole("button", { name: "Profili saxla" }).click();
  await expect(page.getByText("Profil yeniləndi.")).toBeVisible();
  await page.getByRole("button", { name: /Əlavə et/ }).click();
  await page.getByLabel("Bacarıq").last().fill("Playwright");
  await page.getByLabel("Səviyyə").last().selectOption("ADVANCED");
  await page.getByRole("button", { name: "Bacarıqları saxla" }).click();

  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Profili PDF kimi endir" }).click();
  const file = await download;
  expect(file.suggestedFilename()).toMatch(/\.pdf$/);
});

test("portal dashboard has no serious automated accessibility violations", async ({ page }) => {
  await page.goto("/portal/dashboard");
  const results = await new AxeBuilder({ page }).disableRules(["color-contrast"]).analyze();
  const serious = results.violations.filter((item) => ["serious", "critical"].includes(item.impact || ""));
  expect(serious).toEqual([]);
});
