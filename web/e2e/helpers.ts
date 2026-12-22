import { createHmac } from "node:crypto";
import { expect, type Page } from "@playwright/test";

export function hash(id: number, name = "Ali", theme: "dark" | "light" = "dark") {
  const data: Record<string, string> = { auth_date: String(Math.floor(Date.now() / 1000)), query_id: "q", user: JSON.stringify({ id, first_name: name, username: `user${id}` }) };
  const check = Object.keys(data).sort().map((k) => `${k}=${data[k]}`).join("\n");
  const secret = createHmac("sha256", "WebAppData").update("123456:TEST-TOKEN").digest();
  data.hash = createHmac("sha256", secret).update(check).digest("hex");
  const colors = theme === "dark" ? { bg_color: "#17212b" } : { bg_color: "#ffffff" };
  return "#" + new URLSearchParams({ tgWebAppData: new URLSearchParams(data).toString(), tgWebAppVersion: "8.0", tgWebAppPlatform: "ios", tgWebAppThemeParams: JSON.stringify(colors) });
}
export async function open(page: Page, id: number, opts: { path?: string; theme?: "dark" | "light"; drum?: "3d" | "css" } = {}) {
  await page.addInitScript((d) => localStorage.setItem("ir:drum", d), opts.drum ?? "css");
  await page.goto((opts.path ?? "/") + hash(id, "Ali", opts.theme));
}
export async function analyze(page: Page, code: string) {
  await page.getByLabel("Instagram havolasi").fill(`https://www.instagram.com/reel/${code}/?igsh=abc`);
  await page.getByRole("button", { name: "Boshlash" }).click();
}
export async function noOverflow(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
}
export const shot = (page: Page, name: string, fullPage = false) => page.screenshot({ path: `test-results/shots/${name}.png`, fullPage });
