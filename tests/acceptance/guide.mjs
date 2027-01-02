// A6. Bind measured scale and pin positions to fixed engineering-grid controls.
import assert from "node:assert/strict";
import {lstatSync} from "node:fs";
import {join} from "node:path";
import {chromium} from "playwright";

const dir = process.argv[2];
const revised = process.argv[3] === "v2";
const allowed = new Set(["/index.html", "/full.png"]);
if (revised) allowed.add("/context.png").add("/locator.png");
const origin = "http://127.0.0.1";
const result = {verdict: "unverified", scale: "unverified"};
let browser;
try {
  browser = await chromium.launch({
    executablePath: process.env.CHART_CHROMIUM, timeout: 8000,
    args: ["--disable-background-networking"],
  });
  result.verdict = "fail";
  const page = await browser.newPage({
    viewport: {width: 1200, height: 900}, serviceWorkers: "block", reducedMotion: "reduce",
  });
  const errors = [];
  page.setDefaultTimeout(3000);
  page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
  page.on("pageerror", e => errors.push(e.message));
  await page.context().routeWebSocket("**/*", socket => {
    errors.push("WebSocket request");
    return socket.close();
  });
  await page.context().route("**/*", route => {
    const url = new URL(route.request().url());
    try {
      assert.equal(url.origin, origin);
      assert(allowed.has(url.pathname));
      const path = join(dir, url.pathname);
      const file = lstatSync(path);
      assert(file.isFile() && file.size <= 32 * 1024 ** 2);
      return route.fulfill({path});
    } catch {
      errors.push("Unexpected or missing resource");
      return route.abort();
    }
  });
  await page.goto(origin + "/index.html");
  const $ = selector => page.locator(selector);
  const plate = $("#plate");
  assert.equal(await plate.evaluate(el => new URL(el.currentSrc).pathname),
    revised ? "/context.png" : "/full.png");
  assert.equal(await plate.evaluate(el => el.naturalWidth), 4800);
  assert.equal(await plate.evaluate(el => el.naturalHeight), 3000);
  assert.match(await $("footer").innerText(), /Chart Chandler.*Synthetic/i);
  await $("summary").press("Enter");
  const legend = await $(".legend").innerText();
  for (const item of ["Trail", "Road", "Stream", "40 m", "200 m"]) assert(legend.includes(item));
  await $("summary").press("Enter");

  async function measuredWidth() {
    const {width, height} = await plate.boundingBox();
    assert(Math.abs(width/height - 1.6) < .001, "Distorted image");
    const [, digits, unit] = /^([\d.,]+) (km|m)$/.exec(await $("#measure").innerText());
    const expected = Number(digits.replaceAll(",", "")) * (unit === "km" ? 1000 : 1);
    const actual = (await $("#ruler").boundingBox()).width / width * 16000;
    assert(Math.abs(expected - actual) < 1, "Incorrect dynamic scale");
    return width;
  }
  result.scale = "fail";
  await $('[data-view="full"]').press("Enter");
  const width = await measuredWidth();
  await $("#map").press("+");
  assert(await measuredWidth() > width, "Zoom did not enlarge the map");
  result.scale = "pass";
  const before = await plate.boundingBox();
  await $("#map").press("ArrowRight");
  assert((await plate.boundingBox()).x < before.x, "Keyboard pan failed");
  const buttons = $(".stop");
  assert.equal(await buttons.count(), 4);
  for (const [i, [name, x, y]] of [
    ["Alderford",3540,3550], ["West Narrows",5910,4690],
    ["Fern Bridge",8360,7170], ["Kestrel Tor",10830,9310],
  ].entries()) {
    await buttons.nth(i).press("Enter");
    assert((await $("#scrub").getAttribute("aria-valuetext")).includes(name));
    if (revised) {
      const active = $("#map").getByText(name, {exact:true}).first();
      await active.waitFor({state:"visible"});
      assert(await active.evaluate(el => !!el.closest(".stop-label")), "Missing waypoint label");
      const map = await $("#map").boundingBox(), box = await active.boundingBox();
      assert(box.x >= map.x-1 && box.y >= map.y-1 && box.x+box.width <= map.x+map.width+1
          && box.y+box.height <= map.y+map.height+1, "Clipped waypoint label");
      assert(await $("#map .stop-symbol:visible").count() > 0, "Missing waypoint marker");
    }
    const p = await plate.boundingBox();
    const dot = await $("#pin").boundingBox();
    assert(Math.abs(dot.x + dot.width/2 - p.x - x/16000*p.width) < 1, name + " x");
    assert(Math.abs(dot.y + dot.height/2 - p.y - (1-y/10000)*p.height) < 1, name + " y");
  }
  await $("#scrub").press("Home");
  assert.match(await $("#readout").innerText(), /0\.00 km.*488 m/);
  await $("#scrub").press("End");
  assert.match(await $("#readout").innerText(), /13\.43 km.*1,141 m/);
  if (revised) {
    await page.setViewportSize({width:390, height:844});
    await $('[data-view="full"]').click();
    await page.waitForFunction(() => {
      const el = document.getElementById("plate");
      return el.complete && el.currentSrc.endsWith("/locator.png") &&
        el.naturalWidth === 4800 && el.naturalHeight === 3000;
    });
    assert(await measuredWidth() / 16000 < .065, "Expected a generalized mobile map");
  }
  assert.deepEqual(errors, []);
  result.verdict = "pass";
  result.observation = "Chromium " + browser.version() +
    " offline, dynamic scale within 1 m, four pin positions within 1 px, legend, credit and keyboard controls";
} catch (e) {
  // Playwright launch errors can include the operator's executable path.
  result.observation = browser
    ? (e.message.split("\n")[0].slice(0, 200) || "Browser probe failed")
    : "Chromium did not start. Check CHART_CHROMIUM or run pnpm exec playwright install chromium.";
} finally {
  await browser?.close();
}
console.log(JSON.stringify(result));
