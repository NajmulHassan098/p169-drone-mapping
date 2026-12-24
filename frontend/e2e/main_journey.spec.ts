import { expect, test } from "@playwright/test";

/**
 * End-to-end smoke test for the main P169 user journey.
 * Status: UNTESTED — requires Node/Playwright and a running backend API.
 */
test("shows Projects screen and navigates to New Project", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Projects" })).toBeVisible();
  await page.getByRole("link", { name: "New Project" }).first().click();
  await expect(page.getByRole("heading", { name: "New Project" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Start Processing" })).toBeDisabled();
});
