import { expect, test } from "@playwright/test";

test("published public form submits with informed purpose", async ({ page }) => {
  await page.goto("/f/product-inquiry");
  await expect(page.getByRole("heading", { name: "产品咨询" })).toBeVisible();
  await page.getByLabel("姓名").fill("浏览器示例联系人");
  await page.getByLabel("企业").fill("浏览器合成示例有限公司");
  await page.getByLabel("邮箱").fill("browser@example.invalid");
  await page.getByLabel("咨询内容").fill("请回复这份合成咨询");
  await page.getByLabel("回应本次咨询").check();
  await page.getByRole("button", { name: "提交咨询" }).click();
  await expect(page.getByText("已收到您的咨询")).toBeVisible();
});
