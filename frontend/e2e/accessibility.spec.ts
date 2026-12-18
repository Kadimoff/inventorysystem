import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { QA, expect, loginPortal, test } from "./support";

/**
 * Every public and portal page passes axe with all its rules, colour contrast
 * included: one scan per route, failures listed per route with the offending
 * selectors. (2026-12-16: 0 violations on all 28 routes; keep it that way.)
 *
 * Each suite runs twice: in the default dark theme and in the light glass
 * theme (localStorage "innovation-theme" = "light", set before every
 * navigation; every scan checks <html data-theme> really switched).
 */

type Finding = { rule: string; impact: string; targets: string[] };
type Theme = "dark" | "light";

const THEMES: Theme[] = ["dark", "light"];

async function scan(page: Page, route: string, theme: Theme): Promise<Finding[]> {
  await page.goto(route, { waitUntil: "networkidle" });
  const applied = await page.evaluate(() => document.documentElement.dataset.theme || "dark");
  expect(applied, `theme on ${route}`).toBe(theme);
  const results = await new AxeBuilder({ page }).analyze();
  return results.violations.map((item) => ({
    rule: item.id,
    impact: item.impact || "",
    targets: item.nodes.slice(0, 3).map((node) => node.target.join(" ")),
  }));
}

async function scanAll(page: Page, routes: string[], theme: Theme) {
  const failures: Record<string, Finding[]> = {};
  for (const route of routes) {
    const found = await scan(page, route, theme);
    if (found.length) failures[route] = found;
  }
  return failures;
}

/** First slug of a public list, so detail pages are scanned with real content. */
async function firstSlug(page: Page, path: string) {
  const response = await page.request.get(`${QA.backendURL}/api/v2/public/${path}/?limit=1`);
  expect(response.ok()).toBeTruthy();
  const rows = (await response.json()).data as { slug: string }[];
  return rows[0]?.slug;
}

/** First link on a portal list page that matches `pattern` (a detail page). */
async function firstLink(page: Page, list: string, pattern: RegExp) {
  await page.goto(list, { waitUntil: "networkidle" });
  const hrefs = await page.locator("a[href]").evaluateAll((links) =>
    links.map((link) => link.getAttribute("href") || ""),
  );
  return hrefs.find((href) => pattern.test(href));
}

for (const theme of THEMES) {
  test.describe(`${theme} theme`, () => {
    test.beforeEach(async ({ page }) => {
      if (theme === "light")
        await page.addInitScript(() => localStorage.setItem("innovation-theme", "light"));
    });

    test("public pages have no automated accessibility violations", async ({ page }) => {
      test.setTimeout(180_000);
      const routes = ["/", "/news", "/events", "/announcements", "/programs", "/login", "/register", "/forgot-password", "/reset-password", "/rezervasiya", "/rezervasiya/prototip-lab", "/track/kohne-link"];
      for (const [list, kind] of [["/news", "news"], ["/events", "events"], ["/announcements", "announcements"], ["/programs", "programs"]]) {
        const slug = await firstSlug(page, kind);
        if (slug) routes.push(`${list}/${slug}`);
      }
      expect(await scanAll(page, routes, theme)).toEqual({});
    });

    test("portal pages have no automated accessibility violations", async ({ page }) => {
      test.setTimeout(240_000);
      await loginPortal(page);
      await expect(page).toHaveURL(/\/portal\//);
      const routes = [
        "/portal/dashboard", "/portal/applications", "/portal/applications/new", "/portal/programs",
        "/portal/teams", "/portal/ideas", "/portal/resources", "/portal/surveys", "/portal/notifications",
        "/portal/profile", "/portal/account",
      ];
      for (const [list, pattern] of [
        ["/portal/applications", /^\/portal\/applications\/\d+$/],
        ["/portal/programs", /^\/portal\/programs\/applications\/\d+$/],
        ["/portal/teams", /^\/portal\/teams\/\d+$/],
        ["/portal/surveys", /^\/portal\/surveys\/\d+$/],
      ] as const) {
        const detail = await firstLink(page, list, pattern);
        if (detail) routes.push(detail);
      }
      expect(await scanAll(page, routes, theme)).toEqual({});
    });

    test("@mobile public and portal pages have no automated accessibility violations", async ({ page }) => {
      test.setTimeout(240_000);
      const publicRoutes = ["/", "/news", "/programs", "/login", "/register"];
      const failures = await scanAll(page, publicRoutes, theme);
      await loginPortal(page);
      await expect(page).toHaveURL(/\/portal\//);
      Object.assign(
        failures,
        await scanAll(page, ["/portal/dashboard", "/portal/applications", "/portal/applications/new", "/portal/programs", "/portal/profile"], theme),
      );
      expect(failures).toEqual({});
    });
  });
}
