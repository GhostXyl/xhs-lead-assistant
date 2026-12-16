import { expect, test } from "@playwright/test";
import { login } from "./helpers";

test("private workspace requires a session and public pages stay isolated", async ({ page }) => {
  await page.goto("/outreach");
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/f/product-inquiry");
  await expect(page.getByRole("heading", { name: "产品咨询" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "主导航" })).toHaveCount(0);
  await expect(page.getByText("查看完整处理告知")).toBeVisible();
});

test("safe provider labels are visible in the workspace", async ({ page }) => {
  await login(page);
  await expect(page.getByText("测试生成器", { exact: true })).toBeVisible();
  await expect(page.getByText("本地捕获", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "系统设置", exact: true }).click();
  await expect(page.getByText("真实外发", { exact: true })).toBeVisible();
  await expect(page.getByText("关闭", { exact: true }).first()).toBeVisible();
});
