import { expect, type Page } from "@playwright/test";

export async function login(page: Page, email = "admin@example.invalid", password = "DemoPass123!") {
  await page.goto("/login");
  await page.getByLabel("邮箱").fill(email);
  await page.getByLabel("密码").fill(password);
  await page.getByRole("button", { name: "登录", exact: true }).click();
  await expect(page.getByRole("heading", { name: "业务总览" })).toBeVisible();
}
