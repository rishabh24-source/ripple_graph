import { expect, test } from "@playwright/test";

test("loads the accessibility-labelled workspace shell", async ({ page }) => {
  await page.route("**/api/v1/projects", (route) => route.fulfill({ json: [] }));
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /impact/i })).toBeVisible();
});
