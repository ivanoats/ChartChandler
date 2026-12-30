// Check the private rehearsal index, including every link to local evidence.
import assert from "node:assert/strict";
import {stat} from "node:fs/promises";
import {fileURLToPath, pathToFileURL} from "node:url";
import {chromium} from "playwright";

assert.ok(process.argv[2], "Supply the path of the private rehearsal index.html");
const file = pathToFileURL(process.argv[2]);
const root = new URL("../", file);
const browser = await chromium.launch({executablePath: process.env.CHART_CHROMIUM,
  args: ["--disable-background-networking"]});
try {
  const page = await browser.newPage({serviceWorkers: "block"});
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/*", route => {
    if (route.request().url() === file.href) return route.continue();
    errors.push(route.request().url());
    return route.abort();
  });
  await page.goto(file.href);
  assert.match(await page.locator("header").innerText(), /synthetic only/i);
  assert.match(await page.locator("section strong").textContent(), /generated test answers/);
  assert.equal(await page.locator("script,form,input,textarea,iframe").count(), 0);
  assert.deepEqual(await page.locator("tbody").evaluateAll(tables => tables.map(t => t.rows.length)), [12, 3, 4]);
  const links = await page.locator("a").evaluateAll(list => list.map(a => a.href));
  assert.equal(new Set(links).size, 20);
  for (const link of links) {
    assert.ok(link.startsWith(root.href), link);
    assert.ok((await stat(fileURLToPath(link))).isFile(), link);
  }
  for (const width of [1320, 320]) {
    await page.setViewportSize({width, height: 900});
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);
    if (width === 1320 && process.env.REVIEW_SCREEN)
      await page.screenshot({path: process.env.REVIEW_SCREEN, fullPage: true});
  }
  assert.deepEqual(errors, []);
  console.log("Checked local operator tables, 20 links and desktop and phone widths.");
} finally {
  await browser.close();
}
