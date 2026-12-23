import { expect, test } from "@playwright/test";

test("/design is not served in production", async ({ page }) => {
  const response = await page.goto("/design");
  expect(response?.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "Page introuvable" })).toBeVisible();

  const example = await page.goto("/design/exemple");
  expect(example?.status()).toBe(404);
});
