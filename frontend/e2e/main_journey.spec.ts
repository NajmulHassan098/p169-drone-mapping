import { expect, test } from "@playwright/test";

/**
 * End-to-end smoke test for project creation, upload, validation, and honest engine failure.
 * Images are synthetic browser-generated test data. No reconstruction output is mocked.
 */
test("completes the project and upload journey, then reports engine failure honestly", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Get Started" }).first().click();
  await expect(page).toHaveURL(/\/signup$/);
  await page.getByLabel("Full name").fill("Playwright User");
  await page.getByLabel("Email").fill(`playwright-${Date.now()}@example.test`);
  await page.getByLabel("Organisation").fill("Playwright Test");
  await page.getByLabel("Password", { exact: true }).fill("SecurePass123!");
  await page.getByLabel("Confirm password", { exact: true }).fill("SecurePass123!");
  await page.getByRole("button", { name: "Sign Up" }).click();
  await expect(page).toHaveURL(/\/projects$/);
  await expect(page.getByRole("heading", { name: "Projects", exact: true })).toBeVisible();

  await page.goto("/new");
  await expect(page.getByRole("heading", { name: "New Project", exact: true })).toBeVisible();

  await page.getByLabel("Project Name").fill("Playwright Smoke Survey");
  await page.getByLabel("Location").fill("Local test location");
  await page.getByLabel("Coordinate System").selectOption("auto");

  const jpegPayloads = await page.evaluate(() => {
    return Array.from({ length: 3 }, (_, index) => {
      const canvas = document.createElement("canvas");
      canvas.width = 640;
      canvas.height = 480;
      const context = canvas.getContext("2d");
      if (!context) throw new Error("Could not create synthetic test image.");
      context.fillStyle = index === 0 ? "#1d5fd1" : index === 1 ? "#067647" : "#9a5b00";
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.fillStyle = "#ffffff";
      context.fillRect(80 + index * 40, 80 + index * 20, 160, 120);
      return canvas.toDataURL("image/jpeg", 0.9).split(",")[1];
    });
  });

  await page.locator('input[type="file"]').setInputFiles(
    jpegPayloads.map((base64, index) => ({
      name: `synthetic-photo-${index + 1}.jpg`,
      mimeType: "image/jpeg",
      buffer: Buffer.from(base64, "base64"),
    })),
  );

  await expect(page.getByRole("button", { name: "Start Processing" })).toBeEnabled({
    timeout: 30_000,
  });
  await expect(
    page.locator(".banner").filter({ hasText: "Validation summary:" }),
  ).toContainText("3 valid photo");

  await page.getByRole("button", { name: "Start Processing" }).click();
  await expect(page.getByRole("heading", { name: "Processing Status", exact: true })).toBeVisible();
  await expect(page.getByText("State:", { exact: false }).locator("..")).toContainText(
    "Failed",
    { timeout: 30_000 },
  );

  const projectId = new URL(page.url()).pathname.split("/")[2];
  await page.goto(`/projects/${projectId}/downloads`);
  const reportLink = page.getByRole("link", { name: "Download PDF project report" });
  await expect(reportLink).toHaveAttribute(
    "href",
    `/api/v1/projects/${projectId}/report`,
  );
  const [reportDownload] = await Promise.all([
    page.waitForEvent("download"),
    reportLink.click(),
  ]);
  expect(reportDownload.suggestedFilename()).toBe(`project-report-${projectId}.pdf`);
});

test("loads the signup page directly and after refresh", async ({ page }) => {
  await page.goto("/signup");
  await expect(page.getByRole("heading", { name: "Create your account" })).toBeVisible();

  await page.reload();
  await expect(page).toHaveURL(/\/signup$/);
  await expect(page.getByRole("heading", { name: "Create your account" })).toBeVisible();
});

test("sign in opens Projects by default and returns to the protected route", async ({ page }) => {
  const email = `signin-redirect-${Date.now()}@example.test`;
  const password = "SecurePass123!";

  await page.goto("/signup");
  await page.getByLabel("Full name").fill("Playwright Sign In");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Organisation").fill("Playwright Test");
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByLabel("Confirm password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign Up" }).click();
  await expect(page).toHaveURL(/\/projects$/);

  await page.getByRole("button", { name: "Sign Out" }).click();
  await expect(page).toHaveURL(/\/$/);
  await page.goto("/signin");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign In" }).click();
  await expect(page).toHaveURL(/\/projects$/);
  await expect(page.getByRole("heading", { name: "Projects", exact: true })).toBeVisible();

  await page.getByRole("button", { name: "Sign Out" }).click();
  await expect(page).toHaveURL(/\/$/);
  await page.goto("/new?tab=uploads");
  await expect(page).toHaveURL(/\/signin$/);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign In" }).click();
  await expect(page).toHaveURL(/\/new\?tab=uploads$/);
  await expect(page.getByRole("heading", { name: "New Project", exact: true })).toBeVisible();
});

test("successful password reset returns to Sign In and invalid links can be replaced", async ({ page }) => {
  await page.route("**/api/v1/auth/reset-password", async (route) => {
    const body = route.request().postDataJSON() as { token: string };
    if (body.token === "valid-test-token") {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ message: "Password updated. Please sign in with your new password." }),
      });
      return;
    }
    await route.fulfill({
      status: 400,
      contentType: "application/json",
      body: JSON.stringify({ detail: "This reset link is invalid or has expired." }),
    });
  });

  await page.goto("/reset-password?token=valid-test-token");
  await page.getByRole("textbox", { name: "New password", exact: true }).fill("UpdatedSecurePass123!");
  await page.getByRole("textbox", { name: "Confirm new password", exact: true }).fill("UpdatedSecurePass123!");
  await page.getByRole("button", { name: "Reset Password" }).click();
  await expect(page).toHaveURL(/\/signin$/);
  await expect(page.getByText("Password updated. Please sign in with your new password.")).toBeVisible();

  await page.goto("/reset-password?token=expired-test-token");
  await page.getByRole("textbox", { name: "New password", exact: true }).fill("UpdatedSecurePass123!");
  await page.getByRole("textbox", { name: "Confirm new password", exact: true }).fill("UpdatedSecurePass123!");
  await page.getByRole("button", { name: "Reset Password" }).click();
  await expect(page.getByText("This reset link is invalid or has expired.")).toBeVisible();
  await expect(page.getByRole("link", { name: "Request a new reset link" })).toHaveAttribute(
    "href",
    "/forgot-password",
  );
});
