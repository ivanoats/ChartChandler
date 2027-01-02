// A6. Serve only this candidate in memory. No HTTP listener or external data access.
import assert from "node:assert/strict";
import {lstatSync} from "node:fs";
import {join} from "node:path";
import {chromium} from "playwright";

const dir = process.argv[2];
const origin = "http://127.0.0.1";
let browser;
const result = {verdict: "unverified", scale: "unverified"};
try {
  browser = await chromium.launch({
    executablePath: process.env.CHART_CHROMIUM,
    args: ["--enable-unsafe-swiftshader", "--disable-background-networking"],
    timeout: 8000,
  });
  result.verdict = "fail";
  const page = await browser.newPage({
    viewport: {width: 1100, height: 800}, serviceWorkers: "block", reducedMotion: "reduce",
  });
  const errors = [];
  page.setDefaultTimeout(5000);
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
      assert.match(url.pathname, /^\/(index\.html|data\.geojson|brief\.json|assets\/[\w.-]+\.(css|js))$/);
      if (url.pathname.startsWith("/assets/")) assert(lstatSync(join(dir, "assets")).isDirectory());
      const path = join(dir, url.pathname);
      const file = lstatSync(path);
      assert(file.isFile() && file.size <= 16 * 1024 ** 2);
      return route.fulfill({path});
    } catch {
      errors.push("Unexpected or missing resource");
      return route.abort();
    }
  });
  await page.goto(origin + "/index.html");
  await page.locator("#map[data-ready=true] canvas").waitFor();
  const body = await page.locator("body").innerText();
  result.scale = /variable scale/i.test(body) ? "pass" : "fail";
  assert.match(body, /synthetic test data/i, "Missing attribution");
  const key = page.locator("#legend");
  for (const name of ["Start", "End", "Route"]) assert((await key.innerText()).includes(name));
  const stops = page.locator("#features li button");
  assert.equal(await stops.count(), 2);
  const names = await stops.allInnerTexts();
  assert(names.some(n => /Start/.test(n)) && names.some(n => /End/.test(n)));
  await page.waitForFunction(() => {
    const ids = window.chartChandlerFeatures().map(pair => pair.join("/"));
    return ["route/route", "points/route-start", "points/route-end"].every(id => ids.includes(id));
  });
  const canvas = page.locator("#map canvas");
  const before = await canvas.screenshot();
  const toggle = page.locator("#toggle");
  await toggle.press("Space");
  await page.waitForFunction(() => !window.chartChandlerFeatures().some(([id]) => id === "route"));
  const after = await canvas.screenshot();
  assert(!before.equals(after), "No visible layer change");
  await toggle.press("Space");
  await page.waitForFunction(() => window.chartChandlerFeatures().some(([id]) => id === "route"));
  const initial = Number(await page.locator("#zoom").innerText());
  await page.locator(".maplibregl-ctrl-zoom-in").press("Enter");
  await page.waitForFunction(z => Number(document.querySelector("#zoom").textContent) > z, initial);
  await stops.first().press("Enter");
  await page.waitForFunction(() => Number(document.querySelector("#zoom").textContent) === 16);
  assert.equal(await page.locator("#error").innerText(), "");
  assert.deepEqual(errors, []);
  result.verdict = "pass";
  result.observation = "Chromium " + browser.version() + " offline, rendered route and stops, legend, attribution, keyboard zoom and layer toggle";
} catch (error) {
  // Playwright launch errors can include the operator's executable path.
  result.observation = browser
    ? (error.message.split("\n")[0].slice(0, 200) || "Browser probe failed")
    : "Chromium did not start. Check CHART_CHROMIUM or run pnpm exec playwright install chromium.";
} finally {
  await browser?.close();
}
console.log(JSON.stringify(result));
