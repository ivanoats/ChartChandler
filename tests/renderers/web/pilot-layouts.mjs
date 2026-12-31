// Paired operator proofs must never mix editions, scales or sheet numbers.
import assert from "node:assert/strict";
import {readFile, stat} from "node:fs/promises";
import {pathToFileURL} from "node:url";
import {chromium} from "playwright";

const url = pathToFileURL(process.argv[2]);
const load = async name => JSON.parse(await readFile(new URL(name, url), "utf8"));
const plan = await load("plan.json");
const records = await load("evidence.json");
assert.equal(plan.length, 16);
assert.equal(records.length, plan.length);
const sheets = new Map(), pdfs = new Set();
for (const [i, row] of records.entries()) {
  assert.equal(row.brief, plan[i].id);
  assert.equal(row.worker_state, "BLOCKED");
  assert.equal(row.model_calls + row.cost_usd, 0);
  const base = new URL(`registry/${row.binding.job_id}/attempts/${row.binding.attempt_id}/artifacts/`, url);
  const pdf = new URL("atlas.pdf", base);
  assert.ok((await stat(pdf)).isFile());
  pdfs.add(pdf.href);
  row.sheets.forEach((name, n) => sheets.set(new URL(name, base).href, {n, pdf: pdf.href, ...plan[i]}));
}
assert.equal(sheets.size, 24);
assert.equal(pdfs.size, 16);
const browser = await chromium.launch({executablePath: process.env.CHART_CHROMIUM,
  args: ["--disable-background-networking"]});
try {
  const page = await browser.newPage({serviceWorkers: "block", viewport: {width: 1440, height: 900}});
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/*", route => {
    const src = route.request().url();
    if (src === url.href || sheets.has(src)) return route.continue();
    errors.push(src);
    return route.abort();
  });
  await page.goto(url.href);
  const menu = page.getByRole("combobox", {name: "Edition and sheet"});
  assert.equal(await menu.locator("option").count(), 12);
  const seen = new Set();
  for (let index = 0; index < 12; index++) {
    await menu.selectOption({index});
    const view = page.locator("section:visible");
    assert.deepEqual(await view.locator("h2").allTextContents(), ["Folio", "Frieze"]);
    const pair = await view.locator("img").evaluateAll(images => Promise.all(images.map(async image => {
      await image.decode();
      return {url: image.src, full: image.closest("a").href, pdf: image.closest("article").querySelector("a").href};
    })));
    assert.equal(pair.length, 2);
    const [left, right] = pair.map(item => {
      assert.equal(item.url, item.full);
      const sheet = sheets.get(item.url);
      assert.equal(sheet.pdf, item.pdf);
      seen.add(item.url);
      return sheet;
    });
    assert.equal(left.request.composition, "folio");
    assert.deepEqual(right.request, {...left.request, composition: "frieze"});
    assert.equal(left.scale, right.scale);
    assert.equal(left.n, right.n);
    const selected = (await menu.locator("option:checked").innerText()).toLowerCase();
    assert.ok(selected.startsWith(left.request.edition + " · " + left.request.layout));
    if (left.pages > 1) assert.ok(selected.endsWith("sheet " + (left.n+1)));
    if ([0, 4].includes(index) && process.env.REVIEW_SCREEN)
      await page.screenshot({path: process.env.REVIEW_SCREEN+"-"+index+".png", fullPage:true});
  }
  assert.equal(seen.size, sheets.size);
  await page.setViewportSize({width: 320, height: 800});
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 320);
  assert.deepEqual(errors, []);
  console.log("Verified 12 matched sheet pairs and 16 PDFs at desktop and phone widths.");
} finally {
  await browser.close();
}
