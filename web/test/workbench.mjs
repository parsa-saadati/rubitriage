import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import { mkdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { chromium, expect } from "@playwright/test";

const base = process.env.RUBI_BASE_URL || "http://127.0.0.1:8776";
assert.equal((await (await fetch(base + "/v1/config")).json()).demo, true);
const root = fileURLToPath(new URL("../../", import.meta.url));
const python = existsSync(root + "/.venv/Scripts/python.exe")
  ? root + "/.venv/Scripts/python.exe"
  : "python";
const browser = await chromium.launch({
  channel: process.env.RUBI_CHROME_CHANNEL || "chrome",
});
const output = new URL("../../.local/browser/", import.meta.url);
await mkdir(output, { recursive: true });
try {
  for (const [name, width, height] of [
    ["desktop", 1280, 850],
    ["mobile", 390, 844],
  ]) {
    const accounts = JSON.parse(
      execFileSync(python, ["-m", "tests.browser_accounts"], {
        cwd: root,
        encoding: "utf8",
      }),
    );
    const context = await browser.newContext({
      viewport: { width, height },
      hasTouch: name === "mobile",
      permissions: ["clipboard-read", "clipboard-write"],
    });
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", (err) => errors.push(err.message));
    async function login(role, newTour = true) {
      await page.goto(base);
      await expect(page.getByRole("combobox")).toHaveCount(0);
      await page.getByLabel("نام کاربری").fill(accounts[role].username);
      await page.getByLabel("رمز عبور").fill(accounts[role].password);
      await page.getByRole("button", { name: "ورود", exact: true }).click();
      await expect(
        page.getByRole("button", { name: "خروج", exact: true }),
      ).toBeVisible();
      if (newTour) {
        await page.getByRole("button", { name: "متوجه شدم" }).click();
        await expect(page.getByRole("dialog")).toHaveCount(0);
      }
    }
    async function logout() {
      await page.getByRole("button", { name: "خروج", exact: true }).click();
      await expect(page.getByLabel("رمز عبور")).toBeVisible();
    }
    const missingPage = await page.goto(base + "/missing/nested");
    assert.equal(missingPage.status(), 404);
    await expect(
      page.getByRole("heading", { name: "این صفحه پیدا نشد" }),
    ).toBeVisible();
    await page.getByRole("link", { name: "بازگشت به خانه" }).click();
    await login("ambassador");
    await page.getByRole("button", { name: "راهنمای پنل" }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await page.getByRole("button", { name: /ارجاع به تعمیر منطقه‌ای/ }).click();
    await expect(page.getByAltText("پیش‌نمایش تصویر پیوست")).toBeVisible();
    await page.getByRole("button", { name: "ثبت و بررسی گزارش" }).click();
    await page.waitForURL("**/#/tickets/*");
    const ticket = page.url();
    await expect(page.getByText("در صف پشتیبانی", { exact: true })).toBeVisible(
      { timeout: 20000 },
    );
    await expect(
      page.getByText("پیام اولیهٔ سفیر", { exact: true }),
    ).toBeVisible();
    await expect(page.getByText("اقدام‌های داخلی پشتیبان")).toHaveCount(0);
    await logout();
    await login("operator");
    await page.locator(".list-row").first().click();
    await expect(
      page.getByRole("heading", { name: "نتیجهٔ بررسی", exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "نتیجهٔ بررسی تصویر", exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("img", { name: "پیوست گزارش سفیر" }),
    ).toBeVisible();
    const preview = page.getByRole("button", { name: /نمایش تصویر اصلی/ });
    const viewer = page.getByRole("dialog", { name: "تصویر پیوست گزارش" });
    for (const dismiss of ["button", "escape", "backdrop"]) {
      await preview.click();
      const photo = viewer.getByAltText("تصویر اصلی پیوست گزارش");
      await expect(photo).toBeVisible();
      await expect
        .poll(() => photo.evaluate((img) => img.naturalWidth))
        .toBeGreaterThan(0);
      assert.equal(context.pages().length, 1);
      const bounds = await photo.boundingBox();
      assert.ok(
        bounds.x >= 0 &&
          bounds.y >= 0 &&
          bounds.x + bounds.width <= width &&
          bounds.y + bounds.height <= height,
      );
      if (dismiss === "button")
        await viewer.getByRole("button", { name: "بستن تصویر" }).click();
      if (dismiss === "escape") await page.keyboard.press("Escape");
      if (dismiss === "backdrop") await page.mouse.click(2, 2);
      await expect(viewer).toHaveCount(0);
      await expect(preview).toBeFocused();
      assert.equal(page.url(), ticket);
    }
    await page.getByRole("button", { name: "کپی پیام" }).click();
    await expect(page.getByText("پیام کپی شد.")).toBeVisible();
    assert.match(
      await page.evaluate(() => navigator.clipboard.readText()),
      /سفیر گرامی/,
    );
    const check = page.getByRole("checkbox").first();
    await check.check();
    await expect(check).toBeEnabled();
    await page.reload();
    await expect(check).toBeChecked();
    await page.getByText("ثبت ارجاع فنی در گیت‌هاب", { exact: true }).click();
    await page.getByRole("button", { name: "مرور درخواست" }).click();
    await page.getByRole("button", { name: "ثبت رسید نمایشی" }).click();
    await expect(
      page.getByText("رسید نمایشی در همین پرونده ذخیره شد."),
    ).toBeVisible();
    const draft = page.getByRole("button", { name: "استفاده از پیش‌نویس" });
    await draft.click();
    await expect(draft).toBeDisabled();
    await page
      .getByLabel("پاسخ به سفیر", { exact: true })
      .fill("برای هماهنگی تعمیر، دستگاه را خاموش نگه دارید.");
    await expect(draft).toBeEnabled();
    await page.getByRole("button", { name: "ارسال پاسخ به سفیر" }).click();
    await expect(
      page.getByText("در انتظار نتیجهٔ سفیر", { exact: true }),
    ).toBeVisible();
    await page.screenshot({
      path: fileURLToPath(new URL(name + "-result.png", output)),
      fullPage: true,
    });
    assert.ok(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
      "Horizontal overflow: " + name,
    );
    await page.getByRole("link", { name: "سابقهٔ این دستگاه" }).click();
    await expect(page.locator(".list-row")).toHaveCount(1);
    const filter = page.getByRole("combobox", { name: "وضعیت پرونده" });
    const waiting = page.getByRole("option", { name: "در انتظار نتیجهٔ سفیر" });
    if (name === "mobile") {
      await filter.tap();
      await waiting.tap();
    } else {
      await filter.click();
      await waiting.click();
    }
    await expect(filter).toHaveText("در انتظار نتیجهٔ سفیر");
    await page.getByLabel("سابقهٔ سریال").fill("RT-NONE");
    await expect(
      page.getByText("گزارشی با این مشخصات پیدا نشد."),
    ).toBeVisible();
    await page.getByRole("link", { name: "راهنماها", exact: true }).click();
    for (const first of [false, true]) {
      const card = page.locator(".guide-card").first();
      await card.focus();
      await page.keyboard.press("Enter");
      const back = page.getByRole("link", { name: "بازگشت به فهرست راهنماها" });
      await (first ? back.first() : back.last()).click();
      await expect(page.locator(".guide-card")).toHaveCount(5);
    }
    await logout();
    await login("ambassador", false);
    await page.goto(ticket);
    await expect(
      page.getByText("برای هماهنگی تعمیر، دستگاه را خاموش نگه دارید.", {
        exact: true,
      }),
    ).toBeVisible();
    await page.getByRole("button", { name: "هنوز کمک می‌خواهم" }).click();
    await expect(
      page.getByText("در صف پشتیبانی", { exact: true }),
    ).toBeVisible();
    await logout();
    await login("lead");
    const costs = page.getByRole("button", { name: "جزئیات محاسبه" });
    await costs.press("Enter");
    await expect(costs).toHaveAttribute("aria-expanded", "true");
    const calculation = page.getByText(/مبلغ از مصرف ثبت‌شده/);
    await expect(calculation).toBeVisible();
    await costs.press("Space");
    await expect(costs).toHaveAttribute("aria-expanded", "false");
    await expect(calculation).toBeHidden();
    const report = page
      .locator(".case-group")
      .filter({ hasText: accounts.ambassador.username })
      .first();
    await expect(report.getByRole("button")).toContainText("RT-T480");
    await expect(report.getByRole("button")).toHaveAttribute(
      "aria-expanded",
      "false",
    );
    await report.getByRole("button").click();
    await expect(
      report.locator(".timeline").getByText("درخواست بررسی دوباره داد"),
    ).toBeVisible();
    await report.getByRole("button").click();
    await expect(report.locator(".timeline")).toHaveCount(0);
    await page.getByRole("link", { name: "مدیریت اعضا" }).click();
    const alias = "new-" + crypto.randomUUID();
    const rolePicker = page.getByRole("combobox", { name: "نقش عضو" });
    await rolePicker.click();
    await expect(rolePicker).toHaveAttribute("aria-expanded", "true");
    await page.keyboard.press("Escape");
    await expect(rolePicker).toBeFocused();
    await rolePicker.press("ArrowDown");
    await rolePicker.press("End");
    await rolePicker.press("Enter");
    await expect(rolePicker).toHaveText("پشتیبان");
    await page.getByLabel("نام کاربری").fill(alias);
    await page.getByLabel(/رمز اولیه/).fill(crypto.randomUUID());
    await page.getByRole("button", { name: "ساخت حساب" }).click();
    const member = page.locator(".member-row").filter({ hasText: alias });
    await expect(member).toContainText("پشتیبان");
    await expect(rolePicker).toHaveText("سفیر");
    await member.getByRole("button", { name: "قطع دسترسی" }).click();
    await expect(member.getByText("غیرفعال", { exact: true })).toBeVisible();
    await member.getByRole("button", { name: "فعال‌سازی" }).click();
    await expect(member.getByText("فعال", { exact: true })).toBeVisible();
    await page.getByRole("link", { name: "خانه", exact: true }).click();
    const history = page.locator(".account-group").filter({ hasText: alias });
    await history.getByRole("button").click();
    await expect(history.locator(".account-action")).toHaveText([
      "فعال‌سازی دسترسی",
      "قطع دسترسی",
      "ساخت حساب",
    ]);
    await expect(history.locator(".account-actor").first()).toContainText(
      accounts.lead.username,
    );
    await expect(history.locator(".timeline time")).toHaveCount(3);
    await page.goto(ticket);
    await page
      .getByLabel("پاسخ به سفیر", { exact: true })
      .fill("نتیجهٔ تست را تأیید کنید.");
    await page.getByRole("button", { name: "ارسال پاسخ به سفیر" }).click();
    await expect(
      page
        .locator(".bubble.operator .message")
        .filter({ hasText: "نتیجهٔ تست را تأیید کنید." }),
    ).toBeVisible();
    await logout();
    await login("ambassador", false);
    await page.goto(ticket);
    await page.getByRole("button", { name: "مشکل حل شد" }).click();
    await expect(page.getByText("حل‌شده", { exact: true })).toBeVisible();
    await logout();
    await login("operator", false);
    await page.goto(ticket);
    await expect(
      page.getByRole("heading", { name: "نتیجهٔ بررسی", exact: true }),
    ).toBeVisible();
    await expect(page.getByRole("button", { name: "کپی پیام" })).toHaveCount(0);
    await expect(page.getByText("پیش‌نویس پاسخ به سفیر")).toHaveCount(0);
    await page.goto(base + "/#/missing");
    await expect(
      page.getByRole("heading", { name: "این صفحه پیدا نشد" }),
    ).toBeVisible();
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.getByRole("button", { name: "راهنمای پنل" }).click();
    await expect(page.getByRole("dialog")).toHaveCSS("animation-name", "none");
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    assert.deepEqual(errors, []);
    await context.close();
    console.log(name + " role flows passed");
  }
} finally {
  await browser.close();
}
