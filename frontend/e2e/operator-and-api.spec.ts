import { expect, test } from "@playwright/test";
import { loginRoot, QA } from "./support";

test("root operator routes and key redesign components render", async ({ page }) => {
  await loginRoot(page);
  const routes: Array<[string, RegExp]> = [
    ["/", /İdarəetmə|Dashboard|İcmal/i],
    ["/operations/", /Əməliyyat/i],
    ["/products/", /Məhsul/i],
    ["/handover/", /Təhvil/i],
    ["/teams/", /Komanda/i],
    ["/students/", /Tələbə/i],
    ["/ideas/", /İnkubasiya/i],
    ["/suppliers/", /Təchizatçı/i],
    ["/purchases/", /Alış|Satınalma/i],
    ["/programs/", /Proqram/i],
    ["/surveys/", /Sorğu/i],
    ["/content-admin/", /Kontent mərkəzi/i],
    ["/audit/", /Audit/i],
    ["/users/", /İstifadəçi/i],
    ["/settings/", /Ayar|Settings/i],
  ];
  for (const [route, title] of routes) {
    const response = await page.goto(`${QA.backendURL}${route}`);
    expect(response?.status(), route).toBe(200);
    await expect(page.getByRole("heading", { name: title }).first()).toBeVisible();
  }

  await page.goto(`${QA.backendURL}/handover/`);
  await expect(page.locator("#team-detail-shell")).toBeAttached();
  await expect(page.locator("#handover-table tr").filter({ hasText: "QA Test Laptop" })).toBeVisible();

  await page.goto(`${QA.backendURL}/students/`);
  const pdf = page.waitForEvent("download");
  await page.getByRole("link", { name: "Hamısını PDF" }).click();
  expect((await pdf).suggestedFilename()).toMatch(/\.pdf$/);

});

test("operator editable product live search includes input values", async ({ page }) => {
  await loginRoot(page);
  await page.goto(`${QA.backendURL}/products/`);
  const search = page.getByPlaceholder("Avadanlıqlarda axtar...");
  const row = page.locator('tr[data-product-id]').filter({
    has: page.locator('input[data-field="name"][value="QA Test Laptop"]'),
  });
  await expect(row).toBeVisible();
  const started = Date.now();
  await search.fill("QA Test Laptop");
  await expect.poll(
    async () => (Date.now() - started < 250 ? false : row.isVisible()),
    { message: "editable product row remains visible after the debounced search" },
  ).toBe(true);
});

test("API v2 public, auth, ownership and validation contracts", async ({ playwright }) => {
  const anonymous = await playwright.request.newContext({ baseURL: QA.backendURL });
  for (const route of [
    "/health/",
    "/public/bootstrap/",
    "/public/news/",
    "/public/news/qa-portal-xeberi/",
    "/public/events/",
    "/public/events/qa-portal-tedbiri/",
    "/public/programs/",
    "/public/programs/qa-incubation-2026/",
  ]) {
    const response = await anonymous.get(`/api/v2${route}`);
    expect(response.status(), route).toBe(200);
    expect((await response.json()).data).toBeDefined();
  }
  for (const route of [
    "/me/",
    "/dashboard/",
    "/teams/",
    "/ideas/",
    "/products/",
    "/programs/",
    "/surveys/",
    "/notifications/",
  ]) {
    expect((await anonymous.get(`/api/v2${route}`)).status(), route).toBe(401);
  }
  expect((await anonymous.post("/api/v2/auth/refresh/", { data: {} })).status()).toBe(403);

  const auth = await playwright.request.newContext({ baseURL: QA.backendURL });
  const login = await auth.post("/api/v2/auth/login/", {
    data: { identifier: QA.approvedEmail, password: QA.approvedPassword },
  });
  expect(login.status()).toBe(200);
  const loginBody = await login.json();
  expect(loginBody.data.access_token).toBeTruthy();
  const headers = { Authorization: `Bearer ${loginBody.data.access_token}` };

  const me = await auth.get("/api/v2/me/", { headers });
  expect(me.status()).toBe(200);
  expect((await me.json()).data.student_card_number).toBe("QA-APPROVED-001");
  const products = await auth.get("/api/v2/products/?q=i-00001", { headers });
  expect(products.status()).toBe(200);
  const invalidIdea = await auth.post("/api/v2/ideas/", { headers, data: {} });
  expect(invalidIdea.status()).toBe(400);
  expect((await invalidIdea.json()).error.code).toBe("validation_error");
  const missing = await auth.get("/api/v2/products/i-999999/", { headers });
  expect(missing.status()).toBe(404);
  const invalidRequest = await auth.post("/api/v2/me/product-requests/", { headers, data: { items: [] } });
  expect(invalidRequest.status()).toBe(400);

  const cookies = await auth.storageState();
  const csrf = cookies.cookies.find((item) => item.name === "innovation_csrf")?.value;
  expect(csrf).toBeTruthy();
  const refreshed = await auth.post("/api/v2/auth/refresh/", {
    headers: { "X-CSRFToken": csrf!, Origin: process.env.QA_PORTAL_URL || "http://127.0.0.1:3100" },
    data: {},
  });
  expect(refreshed.status()).toBe(200);

  await anonymous.dispose();
  await auth.dispose();
});

test("legacy REST and DRF health contracts remain active", async ({ playwright }) => {
  const request = await playwright.request.newContext({
    baseURL: QA.backendURL,
    extraHTTPHeaders: { Authorization: "Token qa-root-token-2026-functional-audit-0001" },
  });
  const rest = await request.get("/api/v1/health/");
  expect(rest.status()).toBe(200);
  const drf = await request.get("/api/v1/drf/health/");
  expect(drf.status()).toBe(200);
  await request.dispose();
});

test("GraphQL token authentication works without browser CSRF state", async ({ playwright }) => {
  const request = await playwright.request.newContext({
    baseURL: QA.backendURL,
    extraHTTPHeaders: { Authorization: "Token qa-root-token-2026-functional-audit-0001" },
  });
  const graphql = await request.post("/api/v1/graphql/", {
    data: { query: "query { health { status version } }" },
  });
  expect(graphql.status()).toBe(200);
  expect((await graphql.json()).data.health.status).toBe("ok");
  await request.dispose();
});
