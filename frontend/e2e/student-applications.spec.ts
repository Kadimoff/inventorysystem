import type { Page } from "@playwright/test";
import {
  assertNoRuntimeFailures,
  captureRuntimeFailures,
  expect,
  loginPortal,
  openOperator,
  QA,
  test,
} from "./support";

const REFERENCE = /^MRC-\d{4}-\d{5}$/;

type Created = { id: string; reference: string; title: string };

/** Status tag in the page header (server label, e.g. "Göndərilib"). */
const statusTag = (page: Page) => page.locator(".portal-head .tag");

async function loginStudent(page: Page) {
  await loginPortal(page);
  await expect(page).toHaveURL(/\/portal\/dashboard/);
}

/** Runs the new-application wizard up to "Qaralama kimi saxla"; returns the draft's id and MRC reference. */
async function createDraft(page: Page, title: string, category: RegExp): Promise<Created> {
  await page.goto("/portal/applications/new");
  await expect(page.getByRole("heading", { level: 1, name: "Yeni müraciət" })).toBeVisible();
  await page.getByRole("radio", { name: category }).check();
  await page.getByRole("button", { name: "Davam et" }).click();
  await expect(page.getByRole("heading", { level: 2, name: "Müraciətin məlumatı" })).toBeVisible();
  await page.getByLabel("Mövzu", { exact: true }).fill(title);
  await page
    .getByLabel("Təsvir", { exact: true })
    .fill("E2E: elektron müraciət axınının avtomatik yoxlanışı. Lazım olan dəstəyi və səbəbini yazırıq.");
  await page.getByRole("button", { name: "Qaralama kimi saxla" }).click();

  await expect(page).toHaveURL(/\/portal\/applications\/\d+\?just=draft$/);
  await expect(page.getByRole("status").filter({ hasText: "Qaralama saxlanıldı" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
  await expect(statusTag(page)).toHaveText("Qaralama");
  const reference = ((await page.locator(".portal-head .ref").textContent()) || "").trim();
  expect(reference).toMatch(REFERENCE);
  const id = new URL(page.url()).pathname.split("/").pop() || "";
  expect(id).toMatch(/^\d+$/);
  return { id, reference, title };
}

/** Submits the open application from its detail page. */
async function submitFromDetail(page: Page) {
  const next = page.getByRole("region", { name: "Növbəti addım" });
  await next.getByRole("button", { name: "Göndər", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: "Müraciət göndərildi" })).toBeVisible();
  await expect(statusTag(page)).toHaveText("Göndərilib");
  // once sent, the student can no longer edit it
  await expect(next.getByRole("button", { name: "Düzəliş et" })).toHaveCount(0);
}

test.describe.serial("electronic application review round-trip", () => {
  let application: Created;
  const note = `E2E: prototipin eskizini və təxmini büdcəni əlavə edin (${Date.now()}).`;

  test("student saves a draft, finds it by MRC reference and submits it", async ({ page }, testInfo) => {
    const failures = captureRuntimeFailures(page);
    await loginStudent(page);
    application = await createDraft(page, `E2E müraciət ${Date.now()}`, /^Mentorluq/);

    await page.goto("/portal/applications");
    await expect(page.getByRole("heading", { level: 1, name: "Müraciətlər" })).toBeVisible();
    const row = page.getByRole("link", { name: new RegExp(application.title) });
    await expect(row.locator(".c-ref")).toHaveText(application.reference);
    await expect(row.locator(".c-status .tag")).toHaveText("Qaralama");
    await row.click();
    await expect(page).toHaveURL(new RegExp(`/portal/applications/${application.id}$`));
    await expect(page.getByRole("heading", { level: 1, name: application.title })).toBeVisible();

    await submitFromDetail(page);
    await page.goto("/portal/applications");
    await expect(
      page.getByRole("link", { name: new RegExp(application.title) }).locator(".c-status .tag"),
    ).toHaveText("Göndərilib");
    await assertNoRuntimeFailures(failures, testInfo);
  });

  test("operator finds it in the inbox and asks for more information", async ({ browser }) => {
    test.slow(); // signs in to the operator panel in a second browser context
    const operator = await openOperator(browser);
    try {
      const op = operator.page;
      await op.goto(`${QA.backendURL}/applications/`);
      await expect(op.getByRole("heading", { level: 1, name: "Müraciətlər" })).toBeVisible();
      const row = op.getByRole("row").filter({ hasText: application.reference });
      await expect(row).toContainText(application.title);
      await expect(row).toContainText("Göndərilib");
      await row.getByRole("link", { name: application.reference, exact: true }).click();

      await expect(op).toHaveURL(`${QA.backendURL}/applications/${application.id}/`);
      await expect(op.getByRole("heading", { level: 1, name: application.title })).toBeVisible();
      const form = op.locator("form.ad-form");
      await form.locator("#ad-status").selectOption("needs_info");
      await form.locator("#ad-response").fill(note);
      await form.getByRole("button", { name: "Yadda saxla" }).click();

      await expect(op).toHaveURL(`${QA.backendURL}/applications/${application.id}/?status=updated`);
      await expect(op.getByRole("status").filter({ hasText: "Müraciət yeniləndi." })).toBeVisible();
      await expect(op.locator(".ad-status")).toHaveText("Əlavə məlumat tələb olunur");
      await expect(op.locator("#ad-response")).toHaveValue(note);
    } finally {
      await operator.close();
    }
  });

  test("student sees the office's note and the application waits on the dashboard", async ({ page }, testInfo) => {
    const failures = captureRuntimeFailures(page);
    await loginStudent(page);

    await page.goto(`/portal/applications/${application.id}`);
    await expect(page.getByRole("heading", { level: 1, name: application.title })).toBeVisible();
    await expect(statusTag(page)).toHaveText("Əlavə məlumat tələb olunur");
    const officeNote = page.locator('.notice[data-tone="turn"]').filter({ hasText: "Ofis əlavə məlumat istəyir" });
    await expect(officeNote).toContainText(note);
    // needs_info reopens editing and re-submission for the student
    await expect(officeNote.getByRole("button", { name: "Məlumatı yenilə" })).toBeVisible();
    await expect(
      page.getByRole("region", { name: "Növbəti addım" }).getByRole("button", { name: "Yenidən göndər" }),
    ).toBeVisible();
    await expect(page.getByRole("region", { name: "Tarixçə" })).toContainText("Əlavə məlumat istənildi");

    await page.goto("/portal/dashboard");
    const waiting = page.getByRole("region", { name: /^Sizdən gözlənilir/ });
    const item = waiting.getByRole("listitem").filter({ hasText: application.title });
    await expect(item).toContainText(`${application.reference} · ofis əlavə məlumat istəyir`);
    // the link reads "Cavab ver: <title>" (title is in a visually hidden span)
    await expect(
      item.getByRole("link", { name: new RegExp(`^Cavab ver\\s*:\\s*${application.title}$`) }),
    ).toHaveAttribute("href", `/portal/applications/${application.id}`);
    await assertNoRuntimeFailures(failures, testInfo);
  });
});

test("student can withdraw a submitted application", async ({ page }, testInfo) => {
  const failures = captureRuntimeFailures(page);
  await loginStudent(page);
  const second = await createDraft(page, `E2E geri çəkmə ${Date.now()}`, /^Sənəd \/ arayış sorğusu/);
  await submitFromDetail(page);

  const next = page.getByRole("region", { name: "Növbəti addım" });
  await next.getByRole("button", { name: "Geri çək", exact: true }).click();
  await next.getByLabel(/Səbəb/).fill("E2E: müraciət artıq lazım deyil.");
  await next.getByRole("button", { name: "Bəli, geri çək" }).click();

  await expect(page.getByRole("status").filter({ hasText: "Müraciət geri çəkildi" })).toBeVisible();
  await expect(statusTag(page)).toHaveText("Geri çəkildi");
  // a withdrawn application is closed: no submit, edit or withdraw left
  await expect(page.getByRole("region", { name: "Növbəti addım" })).toHaveCount(0);

  await page.goto("/portal/applications");
  await expect(
    page.getByRole("link", { name: new RegExp(second.title) }).locator(".c-status .tag"),
  ).toHaveText("Geri çəkildi");
  await assertNoRuntimeFailures(failures, testInfo);
});
