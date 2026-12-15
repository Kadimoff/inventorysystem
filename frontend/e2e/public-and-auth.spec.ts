import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import {
  assertNoRuntimeFailures,
  captureRuntimeFailures,
  expectPageShell,
  loginPortal,
  QA,
} from "./support";

test.describe("public and authentication surfaces", () => {
  test("@cross-browser public routes render with CSS and without runtime failures", async ({ page }, testInfo) => {
    const failures = captureRuntimeFailures(page);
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
      const response = await page.goto(route);
      expect(response?.status(), route).toBeLessThan(400);
      await expectPageShell(page);
    }
    await assertNoRuntimeFailures(failures, testInfo);
  });

  test("invalid credentials produce a visible error", async ({ page }) => {
    await loginPortal(page, QA.approvedEmail, "wrong-password");
    await expect(page.locator(".error[role=alert]")).toContainText("yanlışdır");
    await expect(page).toHaveURL(/\/login/);
  });

  test("pending student is restricted to the approval page", async ({ page }) => {
    await loginPortal(page, QA.pendingEmail, QA.pendingPassword);
    await expect(page).toHaveURL(/\/portal\/pending/);
    await expect(page.getByRole("heading", { name: /təsdiq/i })).toBeVisible();
    await page.goto("/portal/dashboard");
    await expect(page).toHaveURL(/\/portal\/pending/);
  });

  test("approved student can log in and log out", async ({ page }) => {
    await loginPortal(page);
    await expect(page).toHaveURL(/\/portal\/dashboard/);
    await expect(page.getByRole("heading", { name: "İcmal" })).toBeVisible();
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
  await expect(page.locator(".mobile-nav")).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});
