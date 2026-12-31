import assert from "node:assert/strict";
import { chromium } from "playwright";

const baseURL = process.argv[2] || "http://127.0.0.1:4108";
const browser = await chromium.launch({
  executablePath: process.env.CHART_CHROMIUM || undefined,
});
const errors = [];
try {
  for (const width of [1440, 768, 390, 320]) {
    const phone = width <= 390;
    const p = await browser.newPage({
      baseURL,
      viewport: { width, height: phone ? 844 : 960 },
      hasTouch: phone,
      reducedMotion: "reduce",
      permissions: ["clipboard-read", "clipboard-write"],
    });
    p.setDefaultTimeout(6500);
    p.on("pageerror", (err) => errors.push(err.message));
    p.on("console", (msg) => {
      if (msg.type() === "error") errors.push(msg.text());
    });
    p.on("response", (r) => {
      if (r.status() >= 400) errors.push(r.url());
    });
    const button = (name, root = p) =>
      root.getByRole("button", { name, exact: true });
    async function checkWidth() {
      await p.evaluate(() => document.fonts.ready);
      assert(
        await p.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
        p.url() + " overflows at " + width,
      );
    }
    async function navigate(label) {
      if (width <= 850) await button("Open navigation").click();
      await p
        .getByRole("navigation", { name: "Main" })
        .getByRole("link", { name: label })
        .click();
      await p.waitForLoadState("networkidle");
      await checkWidth();
    }
    await p.goto("/", { waitUntil: "networkidle" });
    await checkWidth();
    const hero = p.locator(".intro-map");
    const dialog = p.getByRole("dialog");
    const paper = hero.locator(".paper");
    const original = await paper.boundingBox();
    await button("Zoom in", hero).click();
    assert((await paper.boundingBox()).width > original.width);
    const surface = hero.locator(".surface");
    await surface.press("ArrowLeft");
    const offset = (await paper.boundingBox()).x;
    await surface.press("ArrowRight");
    assert((await paper.boundingBox()).x < offset);
    await surface.press("Home");
    assert(await button("Zoom out", hero).isDisabled());
    await button("High Pass", hero).click();
    await dialog.waitFor();
    await dialog.locator(".stoplist button[aria-pressed=true]").waitFor();
    assert.equal(await dialog.locator("h3").innerText(), "High Pass");
    await p.keyboard.press("Escape");
    await dialog.waitFor({ state: "hidden" });
    await button("Expand map", hero).click();
    await dialog.waitFor();
    if (width > 390) {
      await button("Next example", dialog).click();
      assert.equal(await dialog.locator("h2").innerText(), "Kestrel Sound");
      await button("Previous example", dialog).click();
      assert.equal(await dialog.locator("h2").innerText(), "Larch Lake");
    }
    await button("Close map", dialog).click();
    await p.getByRole("link", { name: "Explore examples" }).click();
    for (const [name, stop] of [
      ["Larch Lake", "Larch Camp"],
      ["Kestrel Sound", "West Cove"],
      ["Bridgewater", "Market Square"],
    ]) {
      const card = p.locator(".sample").filter({ hasText: name });
      if (phone) await card.tap();
      else await card.click();
      await dialog.waitFor();
      assert.equal(await dialog.locator("h2").innerText(), name);
      assert(await dialog.evaluate((d) => d.scrollWidth <= d.clientWidth));
      await button("Map layers", dialog).click();
      const switches = dialog.getByRole("checkbox");
      await switches.first().uncheck();
      await switches.last().uncheck();
      assert.equal(
        await dialog.locator(".target, .pinname, .sheet text").count(),
        0,
      );
      await switches.last().check();
      await p.keyboard.press("Escape");
      assert(await dialog.isVisible());
      await button(stop, dialog.locator(".stoplist")).click();
      assert.equal(await dialog.locator("h3").innerText(), stop);
      assert((await dialog.locator(".target").count()) >= 3);
      // A resized window or rotated phone keeps the stop and the zoom.
      const zoomed = () =>
        dialog.evaluate((d) => {
          const map = d.querySelector(".detail-map").getBoundingClientRect();
          const paper = d.querySelector(".paper").getBoundingClientRect();
          return paper.width / Math.max(map.width, (map.height * 1200) / 820);
        });
      const { height } = p.viewportSize();
      const zoomBefore = await zoomed();
      await p.setViewportSize(
        phone
          ? { width: height, height: width }
          : { width: width - 90, height },
      );
      await p.waitForFunction(
        (w) => innerWidth === w,
        phone ? height : width - 90,
      );
      await p.waitForTimeout(150);
      assert.equal(await dialog.locator("h3").innerText(), stop);
      assert(Math.abs((await zoomed()) - zoomBefore) < 0.02);
      await p.setViewportSize({ width, height });
      await p.waitForTimeout(150);
      // Names stay readable at every zoom.
      const nameSizes = () =>
        dialog.locator(".pinname").evaluateAll((names) =>
          names.map((t) => {
            const m = t.getScreenCTM();
            return (
              parseFloat(getComputedStyle(t).fontSize) * Math.hypot(m.a, m.b)
            );
          }),
        );
      const readable = (sizes) =>
        sizes.length >= 3 && sizes.every((n) => n > 12 && n < 20);
      assert(readable(await nameSizes()));
      await button("Reset map", dialog).click();
      assert(readable(await nameSizes()), name + " labels at " + width);
      assert(await button("Zoom out", dialog).isDisabled());
      await button("Close map", dialog).click();
    }
    for (const [label, scale] of [
      ["One sheet", "1:40,000"],
      ["Two sheets", "1:30,000"],
    ]) {
      await button(label).click();
      await p.locator(".brief img").evaluate((el) => el.decode());
      assert((await p.locator(".brief p").innerText()).includes(scale));
    }
    await navigate("Documentation");
    const quickstart = p.locator("#quickstart .command");
    async function copyCommand(block) {
      await button("Copy", block).click();
      await button("Copied", block).waitFor();
      return p.evaluate(() => navigator.clipboard.readText());
    }
    assert.match(
      await copyCommand(quickstart.first()),
      /uv sync --project services\/factory --frozen/,
    );
    assert.equal(
      await copyCommand(quickstart.nth(1)),
      "uv run --project services/factory --frozen python scripts/verify_setup.py",
    );
    const oneSheet = await copyCommand(p.locator("#scale .command"));
    assert.match(oneSheet, /workshop\.json \|/);
    assert.match(
      oneSheet,
      /propose - --html runs\/one-sheet\.html/,
    );
    await navigate("Services");
    await p.getByRole("link", { name: "Discuss a project" }).click();
    const mail = new URL(
      await p
        .getByRole("link", { name: "Draft an email" })
        .getAttribute("href"),
    );
    assert.equal(mail.protocol, "mailto:");
    assert.match(mail.searchParams.get("body"), /Who will use the map/);
    await button("Copy email address").click();
    await button("Copied").waitFor();
    assert.equal(
      await p.evaluate(() => navigator.clipboard.readText()),
      mail.pathname,
    );
    console.log(width + "px passed examples, map controls, docs and contact");
    await p.close();
  }
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}
