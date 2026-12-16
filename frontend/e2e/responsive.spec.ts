import { expect, test } from "@playwright/test";
import { login } from "./helpers";

test("375px navigation drawer works without page overflow", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await login(page);
  await page.getByRole("button", { name: "打开导航" }).click();
  const drawer = page.getByRole("dialog", { name: "移动端导航" });
  await expect(drawer).toBeVisible();
  await drawer.getByRole("link", { name: "企业", exact: true }).click();
  await expect(page.getByRole("heading", { name: "统一企业池" })).toBeVisible();
  await expect(drawer).not.toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  expect(overflow).toBe(false);
});
