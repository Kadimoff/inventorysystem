import AxeBuilder from "@axe-core/playwright";
import {
  assertNoRuntimeFailures,
  captureRuntimeFailures,
  expect,
  expectPageShell,
  loginPortal,
  QA,
  test,
} from "./support";

test.describe("public and authentication surfaces", () => {
  test("@cross-browser public routes render with CSS and without runtime failures", async ({ context }, testInfo) => {
    test.slow(); // eleven full page loads against `next dev`
    const failures: string[][] = [];
    const routes = [
      "/",
      "/news",
      "/news/qa-portal-xeberi",
      "/events",
      "/events/qa-portal-tedbiri",
      "/programs",
      "/programs/qa-incubation-2026",
      "/login",
      "/register",
      "/forgot-password",
      "/reset-password",
    ];
    for (const route of routes) {
      // a fresh tab per route keeps one dev-mode renderer from growing across eleven loads
      // (on a low-memory machine earlyoom kills the biggest renderer first: "Page crashed")
      const tab = await context.newPage();
      failures.push(captureRuntimeFailures(tab));
      const response = await tab.goto(route);
      expect(response?.status(), route).toBeLessThan(400);
      await expectPageShell(tab);
      await tab.close();
    }
    await assertNoRuntimeFailures(failures.flat(), testInfo);
  });

  test("invalid credentials produce a visible error", async ({ page }) => {
    await loginPortal(page, QA.approvedEmail, "wrong-password");
    const alert = page.getByRole("alert").filter({ hasText: "Giriş alınmadı" });
    await expect(alert).toContainText("yanlışdır");
    await expect(page).toHaveURL(/\/login/);
  });

  test("pending student is restricted to the approval page", async ({ page }) => {
    await loginPortal(page, QA.pendingEmail, QA.pendingPassword);
    await expect(page).toHaveURL(/\/portal\/pending/);
    await expect(page.getByRole("heading", { level: 1, name: "Hesabınız yoxlanılır" })).toBeVisible();
    await expect(page.getByRole("list", { name: "Qeydiyyatın mərhələləri" })).toContainText("Ofis yoxlayır");
    await page.goto("/portal/dashboard");
    await expect(page).toHaveURL(/\/portal\/pending/);
  });

  test("approved student can log in and log out", async ({ page }) => {
    await loginPortal(page);
    await expect(page).toHaveURL(/\/portal\/dashboard/);
    // the dashboard title greets the student by first name; "İcmal" is the fallback
    await expect(page.getByRole("heading", { level: 1, name: /^(Salam, \S+|İcmal)$/ })).toBeVisible();
    await expect(page.getByRole("region", { name: /^Sizdən gözlənilir/ })).toBeVisible();
    await page.getByRole("button", { name: "Çıxış" }).click();
    await expect(page).toHaveURL(/\/login/);
  });

  test("registration completes through the development OTP fallback", async ({ page }) => {
    const suffix = `${Date.now()}`;
    await page.goto("/register");
    const details = page.locator("form").first();
    await details.locator('[name="first_name"]').fill("Yeni");
    await details.locator('[name="last_name"]').fill("Audit");
    await details.locator('[name="father_name"]').fill("Test oğlu");
    await details.locator('[name="student_card_number"]').fill(`QA-REG-${suffix}`);
    await details.locator('[name="email"]').fill(`qa.reg.${suffix}@example.com`);
    await page.getByRole("button", { name: "Təsdiq kodu göndər" }).click();
    const debug = page.getByText(/Development kodu:/);
    await expect(debug).toBeVisible();
    const otp = (await debug.textContent())?.match(/\d{6}/)?.[0];
    expect(otp).toBeTruthy();
    await page.locator('[name="otp"]').fill(otp!);
    await page.getByRole("button", { name: "Kodu yoxla" }).click();
    await page.locator('[name="password"]').fill("QA-New-2026!Secure");
    await page.locator('[name="password_confirm"]').fill("QA-New-2026!Secure");
    await page.getByRole("button", { name: /Qeydiyyatı tamamla/ }).click();
    await expect(page).toHaveURL(/\/portal\/pending/);
  });

  test("registration fields have programmatic accessible labels", async ({ page }) => {
    await page.goto("/register");
    const results = await new AxeBuilder({ page }).withRules(["label"]).analyze();
    expect(results.violations).toEqual([]);
  });
});

test("@mobile public and portal login layouts do not overflow horizontally", async ({ page }) => {
  for (const route of ["/", "/login", "/register"]) {
    await page.goto(route);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow, `${route} horizontal overflow`).toBeLessThanOrEqual(1);
  }
  await loginPortal(page);
  await expect(page.getByRole("navigation", { name: "Mobil naviqasiya" })).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});
