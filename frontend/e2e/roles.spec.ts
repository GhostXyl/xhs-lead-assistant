import { expect, test } from "@playwright/test";
import { login } from "./helpers";

for (const email of ["sales@example.invalid", "auditor@example.invalid"]) {
  test(`read-only role pages remain usable: ${email}`, async ({ page }) => {
    await login(page, email);
    await page.getByRole("link", { name: "企业", exact: true }).click();
    await expect(page.getByRole("heading", { name: "统一企业池" })).toBeVisible();
    await expect(page.getByRole("button", { name: "手工创建" })).toHaveCount(0);
    await page.getByRole("link", { name: "集客表单", exact: true }).click();
    await expect(page.getByRole("heading", { name: "集客表单" })).toBeVisible();
    await expect(page.getByRole("button", { name: "创建表单" })).toHaveCount(0);
  });
}
