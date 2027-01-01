import { expect, test } from "@playwright/test";

test("resumes a multi-chunk upload after interruption and explains invalid content", async ({
  page,
}) => {
  await page.goto("/signup");
  await page.getByLabel("Full name").fill("Upload Test User");
  await page.getByLabel("Email").fill(`upload-${Date.now()}@example.test`);
  await page.getByLabel("Organisation").fill("Upload Test");
  await page.getByLabel("Password", { exact: true }).fill("SecurePass123!");
  await page.getByLabel("Confirm password", { exact: true }).fill("SecurePass123!");
  await page.getByRole("button", { name: "Sign Up" }).click();
  await expect(page).toHaveURL(/\/projects$/);

  await page.goto("/new");
  await page.getByLabel("Project Name").fill("Upload Resume Test");
  await page.getByLabel("Location").fill("Local test");

  const generatedJpeg = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 800;
    canvas.height = 600;
    const context = canvas.getContext("2d");
    if (!context) throw new Error("Could not create synthetic test image.");
    context.fillStyle = "#2674c8";
    context.fillRect(0, 0, canvas.width, canvas.height);
    return canvas.toDataURL("image/jpeg", 0.9).split(",")[1];
  });
  const fileBytes = Buffer.concat([
    Buffer.from(generatedJpeg, "base64"),
    Buffer.alloc(5 * 1024 * 1024),
  ]);
  expect(fileBytes.length).toBeGreaterThan(5 * 1024 * 1024);

  let initRequests = 0;
  const chunkRequests: number[] = [];
  let interruptSecondChunk = true;
  await page.route("**/api/v1/projects/*/uploads/init", async (route) => {
    initRequests += 1;
    await route.continue();
  });
  await page.route("**/api/v1/projects/*/uploads/*/chunks/*", async (route) => {
    const chunkIndex = Number(new URL(route.request().url()).pathname.split("/").pop());
    chunkRequests.push(chunkIndex);
    if (chunkIndex === 1 && interruptSecondChunk && chunkRequests.filter((i) => i === 1).length <= 3) {
      await route.abort("internetdisconnected");
      return;
    }
    if (chunkIndex === 1) interruptSecondChunk = false;
    await route.continue();
  });

  await page.locator('input[type="file"]').setInputFiles({
    name: "resume-test.jpg",
    mimeType: "image/jpeg",
    buffer: fileBytes,
  });

  const retryButton = page.getByRole("button", { name: "Retry upload" });
  await expect(retryButton).toBeVisible({ timeout: 30_000 });
  await expect(
    page.getByRole("alert").getByText(
      "Could not reach the mapping service. Check that the backend is running, then retry.",
    ),
  ).toBeVisible();
  expect(initRequests).toBe(1);
  expect(chunkRequests.filter((index) => index === 0)).toHaveLength(1);
  expect(chunkRequests.filter((index) => index === 1)).toHaveLength(3);

  await retryButton.click();
  await expect(page.getByRole("cell", { name: "resume-test.jpg" })).toBeVisible({
    timeout: 30_000,
  });
  expect(initRequests).toBe(1);
  expect(chunkRequests.filter((index) => index === 0)).toHaveLength(1);
  expect(chunkRequests.filter((index) => index === 1)).toHaveLength(4);

  await page.locator('input[type="file"]').setInputFiles({
    name: "not-a-photo.jpg",
    mimeType: "image/jpeg",
    buffer: Buffer.from("%PDF-1.7 not an image"),
  });
  await expect(page.getByText(/Unsupported file content \(application\/pdf\)/)).toBeVisible({
    timeout: 30_000,
  });
  await expect(page.getByText(/renaming another file type to \.jpg or \.tif will not work/i)).toBeVisible();
});
