import { expect, test } from "@playwright/test";
import { login } from "./helpers";

test("all primary navigation reaches real pages", async ({ page }) => {
  await login(page);
  const destinations = [
    ["数据源", "数据源与准入"],
    ["导入中心", "文件导入"],
    ["企业", "统一企业池"],
    ["线索池", "线索池"],
    ["ICP 配置", "ICP 规则"],
    ["集客表单", "集客表单"],
    ["触达任务", "触达任务"],
    ["抑制名单", "抑制名单"],
    ["权利请求", "权利请求"],
    ["审计日志", "审计日志"],
  ] as const;
  for (const [link, heading] of destinations) {
    await page.getByRole("link", { name: link, exact: true }).click();
    await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
  }
});
