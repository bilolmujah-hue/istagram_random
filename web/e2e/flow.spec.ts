import { expect, test } from "@playwright/test";
import { analyze, noOverflow, open, shot } from "./helpers";

test("to'liq yo'l: havoladan natijagacha", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && !/404/.test(m.text()) && errors.push(m.text()));
  await open(page, 100);
  await expect(page.getByText("Hozircha bo‘sh")).toBeVisible();
  await analyze(page, "FLOW11");
  await expect(page.getByRole("heading", { name: "Odamlar yig‘ilmoqda" })).toBeVisible();
  await page.reload(); // yopib-ochilganda davomidan ko'rsatadi
  await expect(page.getByRole("heading", { name: /Tanlovda \d+ kishi/ })).toBeVisible({ timeout: 20000 });
  await expect(page.getByText("Postda 519 komment")).toBeVisible();
  await expect(page.getByText(/^Postning [34] xil kunidan olindi$/)).toBeVisible();
  await noOverflow(page);
  await page.waitForTimeout(400);
  await shot(page, "panel", true);

  await page.getByRole("button", { name: /Random g‘olib/ }).click();
  const count = page.getByTestId("count");
  await expect(count).toHaveText(/^\d+$/);
  const all = Number(await count.textContent());
  await page.getByRole("button", { name: "Qo‘shimcha shartlar" }).click();
  await page.getByRole("button", { name: "Kamida nechta @belgilash: oshirish" }).click();
  await expect.poll(async () => Number(await count.textContent())).toBeLessThan(all);
  await page.waitForTimeout(400);
  await shot(page, "filters");
  await page.getByLabel(/Kalit so‘z/).fill("bunday so'z yo'q");
  await expect(page.getByText("hech kim mos kelmadi")).toBeVisible();
  await expect(page.getByRole("button", { name: "G‘olibni tanlash" })).toBeDisabled();
  await page.getByLabel(/Kalit so‘z/).fill("");
  await page.getByRole("button", { name: "Kamida nechta @belgilash: kamaytirish" }).click();
  await expect(count).toHaveText(String(all));
  await page.getByRole("button", { name: "Zaxira g‘oliblar: oshirish" }).click();
  await page.getByRole("button", { name: "G‘olibni tanlash" }).click();

  await expect(page.getByRole("button", { name: "O‘tkazib yuborish" })).toBeVisible();
  await expect(page.getByText(`${all} kishi, har biriga bitta imkoniyat`)).toBeVisible();
  const sound = page.getByRole("button", { name: "Ovozni yoqish" }); // doim o'chiq boshlanadi
  await expect(sound).toHaveAttribute("aria-pressed", "false");
  await sound.click();
  await expect(page.getByRole("button", { name: "Ovozni o‘chirish" })).toHaveAttribute("aria-pressed", "true");
  for (const name of ["Aralashtirilmoqda", "G‘olib tanlanmoqda", "Shar chiqyapti", "G‘olib"]) await expect(page.getByRole("heading", { name, exact: true })).toBeVisible();
  await page.waitForTimeout(900);
  await shot(page, "reel");
  await expect(page.getByTestId("winner")).toBeVisible({ timeout: 9000 });
  await page.waitForTimeout(700);
  await shot(page, "result", true);
  await expect(page.getByTestId("pool")).toHaveText(`${all} kishi ichidan tanlandi`);
  await expect(page.getByTestId("how")).toHaveText(new RegExp(`^Postda 519 komment, tanlovda ${all} kishi\\. Postning [34] xil kunidan olindi\\.$`));
  const first = await page.getByTestId("winner").textContent();
  await expect(page.getByText("1-urinish")).toBeVisible();
  await expect(page.getByText("Zaxira g‘oliblar")).toBeVisible();
  await noOverflow(page);

  await page.getByRole("button", { name: /Yana yangi/ }).click();
  await page.getByRole("button", { name: "O‘tkazib yuborish" }).click();
  await expect(page.getByText("2-urinish, jami 2 ta")).toBeVisible();
  expect(await page.getByTestId("winner").textContent()).not.toBe(first);
  await page.getByRole("button", { name: "Natijani ulashish" }).click();
  await expect(page.getByRole("dialog", { name: "Rasm yuborildi" })).toBeVisible();
  await page.waitForTimeout(400);
  await shot(page, "shared");
  expect(errors).toEqual([]);
});

test("eng ko'p layk, layk yig'magan, kommentlar, tarix", async ({ page, context }) => {
  await open(page, 101);
  await analyze(page, "MODES9");
  await page.getByRole("button", { name: /Eng ko‘p layk/ }).click({ timeout: 15000 });
  await expect(page.getByText(/Durang/)).toBeVisible();
  await expect(page.getByTestId("pool")).toHaveText(/^Tanlovdagi \d+ kishi ichida$/);
  await expect(page.getByRole("heading", { name: "Top 10" })).toBeVisible();
  await page.waitForTimeout(700);
  await shot(page, "top");
  const id = (await page.locator("dt:has-text('Tanlov ID') + dd").textContent())!;
  await page.goBack();
  await page.getByRole("link", { name: /Layk yig‘magan/ }).click();
  await expect(page.getByRole("heading", { name: /kishi layk olmagan/ })).toBeVisible();
  await page.waitForTimeout(400);
  await shot(page, "zero");
  await page.getByRole("button", { name: /Shulardan random/ }).click();
  await page.getByRole("button", { name: "G‘oliblar soni: oshirish" }).click();
  await page.getByRole("button", { name: "G‘olibni tanlash" }).click();
  await page.getByRole("button", { name: "O‘tkazib yuborish" }).click();
  await expect(page.getByTestId("winner")).toHaveText("2 ta g‘olib");
  await page.waitForTimeout(900);
  await shot(page, "multi", true);
  await page.goBack();
  await page.goBack();
  await page.getByRole("link", { name: "Tanlovdagi odamlar" }).click();
  await expect(page.getByText(/^\d+ kishi, har biridan bitta komment$/)).toBeVisible();
  await page.mouse.wheel(0, 9000);
  await expect.poll(() => page.getByRole("button", { name: /profilini ochish/ }).count()).toBeGreaterThan(30);
  await page.evaluate(() => scrollTo(0, 0));
  await page.getByRole("searchbox").fill("<b>qalin");
  await expect(page.getByText(/ta topildi/)).toBeVisible();
  await expect(page.getByText("Bu <b>qalin</b> emas, oddiy matn").first()).toBeVisible();
  await shot(page, "comments");
  await page.getByRole("searchbox").fill("zzzzqqq");
  await expect(page.getByText("Hech narsa topilmadi")).toBeVisible();
  await page.goto("/history");
  await expect(page.getByText("Eng ko‘p layk")).toBeVisible();
  await shot(page, "history");
  await page.getByRole("button", { name: "Tahlillar" }).click();
  await expect(page.getByText(/^\d+ kishi$/)).toBeVisible();

  const guest = await context.browser()!.newPage({ viewport: { width: 390, height: 844 } });
  await guest.goto(`/r/${id}`); // Telegramsiz, begona odam
  await expect(guest.getByText("Tasdiqlangan natija")).toBeVisible();
  await expect(guest.getByRole("button", { name: /ulashish/ })).toHaveCount(0);
  await guest.waitForTimeout(600);
  await shot(guest, "public", true);
  await guest.goto("/r/yoq");
  await expect(guest.getByText("Bunday natija yo‘q")).toBeVisible();
  await guest.goto("/");
  await expect(guest.getByText("Ilova Telegram ichida ochiladi")).toBeVisible();
  await guest.close();
});

test("xatolar va limit", async ({ page, context }) => {
  test.setTimeout(90_000);
  await open(page, 102);
  await page.getByRole("button", { name: "Boshlash" }).click();
  await expect(page.getByRole("alert")).toContainText("Havola kiritilmagan");
  for (const [link, text] of [["salom", "Havola noto‘g‘ri"], ["https://instagram.com/ali/", "profil havolasi"], ["https://instagram.com/stories/ali/1/", "story havolasi"]]) {
    await page.getByLabel("Instagram havolasi").fill(link);
    await page.getByRole("button", { name: "Boshlash" }).click();
    await expect(page.getByRole("alert")).toContainText(text);
  }
  await shot(page, "home-error");
  await context.setOffline(true);
  await page.getByRole("button", { name: "Boshlash" }).click();
  await expect(page.getByRole("alert")).toContainText("Internet yo‘q");
  await context.setOffline(false);
  await analyze(page, "PRIVATE7");
  await expect(page.getByRole("heading", { name: "Post ochilmadi" })).toBeVisible({ timeout: 15000 });
  await page.waitForTimeout(300);
  await shot(page, "failed");
  await page.getByRole("button", { name: "Bosh sahifa" }).click();
  await analyze(page, "BIG777");
  await expect(page.getByRole("heading", { name: /Tanlovda 1\s\d{3} kishi/ })).toBeVisible({ timeout: 40000 });
  await open(page, 102);
  for (const code of ["LIM001", "LIM002", "LIM003", "LIM004"]) {
    await analyze(page, code);
    await expect(page.getByRole("heading", { name: /tekshirilmoqda|yig‘ilmoqda|Saralan/ })).toBeVisible();
    await page.goBack();
  }
  await analyze(page, "LIM005");
  await expect(page.getByRole("alert")).toContainText("Bugungi limitingiz tugadi");
});

test("admin", async ({ page }) => {
  await open(page, 1);
  await page.getByRole("link", { name: "Admin paneli" }).click();
  await expect(page.getByText("taxminiy Apify xarajati")).toBeVisible();
  await page.getByRole("button", { name: "Limitlarni saqlash" }).click();
  await expect(page.getByText("Limitlar saqlandi")).toBeVisible();
  await page.getByRole("button", { name: /@user1/ }).first().click();
  await page.getByRole("switch", { name: /Bloklash/ }).click();
  await page.getByRole("button", { name: "Saqlash", exact: true }).click();
  await expect(page.getByText(/Adminni bloklab|Saqlandi/)).toBeVisible();
  await page.keyboard.press("Escape");
  await page.waitForTimeout(500);
  await shot(page, "admin", true);
  const other = await page.context().browser()!.newPage();
  await open(other, 103, { path: "/admin" });
  await expect(other.getByText("faqat admin uchun")).toBeVisible();
  await other.close();
});

test.describe("3D", () => {
  test.use({ deviceScaleFactor: 1 });
  for (const theme of ["dark", "light"] as const) {
  test(`3D ko'rinish: ${theme}`, async ({ page }) => {
    test.setTimeout(90_000);
    await open(page, theme === "dark" ? 110 : 111, { theme, drum: "3d" });
    await expect(page.locator("canvas").first()).toBeVisible();
    await page.waitForTimeout(2500);
    const fps = await page.evaluate(() => new Promise((r) => { let n = 0; const t = performance.now(); const f = () => (++n, performance.now() - t < 1000 ? requestAnimationFrame(f) : r(n)); f(); }));
    console.log(`fps ${theme}: ${fps}`);
    await shot(page, `home-3d-${theme}`);
    await analyze(page, theme === "dark" ? "SLOW3D1" : "SLOW3D2");
    await page.waitForTimeout(5000);
    await shot(page, `loading-3d-${theme}`);
    await expect(page.getByRole("heading", { name: /Tanlovda/ })).toBeVisible({ timeout: 40000 });
    await page.waitForTimeout(1500);
    await shot(page, `panel-3d-${theme}`);
    await page.getByRole("button", { name: /Random g‘olib/ }).click();
    await page.getByRole("button", { name: "G‘olibni tanlash" }).click();
    for (const [name, wait] of [["gather", 500], ["mix", 1300], ["slow", 2300], ["exit", 1500], ["open", 1500]] as const) {
      await page.waitForTimeout(wait);
      await shot(page, `reel-3d-${theme}-${name}`);
    }
  });
  }
});

test("360px ekran va kam harakat rejimi", async ({ browser }) => {
  const page = await browser.newPage({ viewport: { width: 360, height: 640 }, reducedMotion: "reduce" });
  await open(page, 120);
  await noOverflow(page);
  await shot(page, "home-360");
  await analyze(page, "SMALL36");
  await expect(page.getByRole("heading", { name: /Tanlovda \d kishi/ })).toBeVisible({ timeout: 15000 });
  await noOverflow(page);
  await page.getByRole("button", { name: /Random g‘olib/ }).click();
  await page.getByRole("button", { name: "G‘olibni tanlash" }).click();
  await expect(page.getByTestId("winner")).toBeVisible();
  await expect(page.getByTestId("pool")).toHaveText(/^\d kishi ichidan tanlandi$/);
  await noOverflow(page);
  for (const path of ["/history"]) { await page.goto(path); await noOverflow(page); }
  const small = await page.evaluate(() => [...document.querySelectorAll("button, a")].filter((b) => { const r = b.getBoundingClientRect(); return r.height > 0 && r.height < 44; }).map((b) => b.textContent));
  expect(small).toEqual([]);
  await page.close();
});
