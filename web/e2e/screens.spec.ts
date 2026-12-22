import { expect, test, type Page } from "@playwright/test";
import { analyze, hash, noOverflow, open } from "./helpers";

/** Haqiqiy Telegram SDK, faqat ilova tomoni (postEvent) soxta. */
async function telegram(page: Page, answer: "ok" | "UNSUPPORTED", top = 46) {
  await page.addInitScript(([mode, inset]) => {
    const calls: string[] = [];
    const send = (type: string, data: unknown) => setTimeout(() => (window as any).Telegram.WebView.receiveEvent(type, data), 20);
    Object.assign(window, { calls, TelegramWebviewProxy: { postEvent: (type: string) => {
      calls.push(type);
      if (type === "web_app_request_content_safe_area" && (window as any).Telegram?.WebApp?.isFullscreen) send("content_safe_area_changed", { top: inset, bottom: 0, left: 0, right: 0 });
      if (type === "web_app_request_fullscreen") {
        if (mode !== "ok") return send("fullscreen_failed", { error: mode });
        send("fullscreen_changed", { is_fullscreen: true });
        send("content_safe_area_changed", { top: inset, bottom: 0, left: 0, right: 0 });
      }
      if (type === "web_app_exit_fullscreen") {
        send("fullscreen_changed", { is_fullscreen: false });
        send("content_safe_area_changed", { top: 0, bottom: 0, left: 0, right: 0 });
      }
    } } });
  }, [answer, top] as const);
}
const calls = (page: Page, name: string) => page.evaluate((n) => (window as any).calls.filter((c: string) => c === n).length, name);
const safeTop = (page: Page) => page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue("--inset-top"));

test("fullscreen: ochiladi, chiqilsa majburlamaydi, joylashuv yangilanadi", async ({ page }) => {
  await telegram(page, "ok");
  await open(page, 300);
  const small = page.getByRole("button", { name: "Kichraytirish" });
  await expect(small).toBeVisible();
  expect(await calls(page, "web_app_expand")).toBe(1);
  expect(await safeTop(page)).toBe("46px");
  expect((await small.boundingBox())!.y).toBeGreaterThanOrEqual(46);
  await small.click();
  await expect(page.getByRole("button", { name: "To‘liq ekran" })).toBeVisible();
  expect(await safeTop(page)).toBe("0px");
  await page.reload();
  await expect(page.getByRole("button", { name: "To‘liq ekran" })).toBeVisible();
  expect(await calls(page, "web_app_request_fullscreen")).toBe(0);
  await page.getByRole("button", { name: "To‘liq ekran" }).click();
  await expect(small).toBeVisible();
});

test("fullscreen: qo'llamasa yoki Telegram eski bo'lsa oddiy holat", async ({ page, browser }) => {
  await telegram(page, "UNSUPPORTED");
  await open(page, 301);
  await expect(page.getByRole("button", { name: "Boshlash" })).toBeVisible();
  await page.waitForTimeout(200);
  await expect(page.getByRole("button", { name: /ekran|Kichraytirish/ })).toHaveCount(0);
  const old = await browser.newPage();
  await telegram(old, "ok");
  await old.goto("/" + hash(302).replace("tgWebAppVersion=8.0", "tgWebAppVersion=7.0"));
  await expect(old.getByRole("button", { name: "Boshlash" })).toBeVisible();
  expect(await calls(old, "web_app_request_fullscreen")).toBe(0);
  expect(await calls(old, "web_app_expand")).toBe(1);
  await old.close();
});

const SIZES = [[360, 740], [390, 844], [1366, 768], [1920, 1080]] as const;
SIZES.forEach(([width, height], i) => {
  test(`hamma ekran ${width}x${height}`, async ({ browser }) => {
    test.setTimeout(120_000);
    const phone = width < 900;
    const page = await browser.newPage({ viewport: { width, height }, isMobile: phone, hasTouch: phone });
    await telegram(page, "ok", phone ? 86 : 46);
    const shot = async (name: string, wait = 900) => {
      await page.waitForTimeout(wait);
      await noOverflow(page);
      await page.screenshot({ path: `test-results/sizes/${width}-${name}.png` });
    };
    await page.goto("about:blank");
    await open(page, i === 3 ? 1 : 310 + i, { drum: "3d", theme: width === 1366 ? "light" : "dark" });
    await expect(page.getByRole("button", { name: "Kichraytirish" })).toBeVisible();
    await shot("1home", 1800);
    await analyze(page, `BIGSIZES${width}`);
    await expect(page.getByTestId("collected")).toHaveText(/\d+ har xil odam/, { timeout: 15_000 });
    await shot("2loading", 1500);
    await page.getByRole("button", { name: /Random g‘olib/ }).waitFor({ timeout: 60_000 });
    await shot("3panel", 1300);
    await page.getByRole("button", { name: /Random g‘olib/ }).click();
    await expect(page.getByTestId("count")).toHaveText(/\d/);
    await shot("4sheet");
    await page.getByRole("button", { name: "G‘olibni tanlash" }).click();
    await shot("5mix", 2300);
    await page.getByRole("heading", { name: "Shar chiqyapti" }).waitFor();
    await shot("5out", 550);
    await page.getByRole("heading", { name: "G‘olib", exact: true }).waitFor();
    await shot("5reveal", 1000);
    if (phone) await page.getByRole("button", { name: "O‘tkazib yuborish" }).click();
    else {
      // Shar chapda, karta o'ngda: ustma-ust tushmaydi
      const card = (await page.locator("main.page").boundingBox())!;
      expect(card.x).toBeGreaterThan(width * 0.45);
      expect(card.x + card.width).toBeLessThan(width);
    }
    await expect(page.getByTestId("winner")).toBeVisible();
    await shot("6result", 3500);
    await page.goBack();
    await page.getByRole("button", { name: /Eng ko‘p layk/ }).click();
    await expect(page.getByRole("heading", { name: "Top 10" })).toBeVisible();
    await shot("7top", 3500);
    await page.goBack();
    await page.getByRole("link", { name: "Tanlovdagi odamlar" }).click();
    await expect(page.getByText(/kishi, har biridan bitta komment$/)).toBeVisible();
    const title = (await page.getByRole("heading", { name: "Kommentlar" }).boundingBox())!;
    expect(title.y + title.height).toBeLessThanOrEqual((await page.getByRole("searchbox").boundingBox())!.y);
    await shot("8comments");
    await page.goBack();
    await page.getByRole("link", { name: /Layk yig‘magan/ }).click();
    await expect(page.getByRole("button", { name: /Shulardan/ })).toBeVisible();
    await shot("9zero");
    await page.goto("/history");
    await expect(page.getByText("1-urinish")).toBeVisible();
    await shot("a-history");
    if (i === 3) {
      await page.goto("/admin");
      await expect(page.getByText("taxminiy Apify")).toBeVisible();
      await shot("b-admin");
    }
    await page.close();
  });
});
