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
    const url = route.request().url();
    if (url === file.href || url === new URL("styles.html", file).href ||
        (url.startsWith(new URL("registry/", file).href) && url.endsWith(".png")))
      return route.continue();
    errors.push(route.request().url());
    return route.abort();
  });
  await page.goto(file.href);
  assert.match(await page.locator("header").innerText(), /synthetic only/i);
  assert.match(await page.locator("section strong").textContent(), /generated test answers/);
  assert.equal(await page.locator("script,form,input,textarea,iframe").count(), 0);
  const guided = await page.locator('a[href="styles.html"]').count() === 1;
  assert.deepEqual(await page.locator("tbody").evaluateAll(tables => tables.map(t => t.rows.length)), [guided ? 52 : 12, 3, 4]);
  const links = await page.locator("a").evaluateAll(list => list.map(a => a.href));
  assert.equal(new Set(links).size, guided ? 61 : 20);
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
  if (guided) {
    await page.setViewportSize({width: 1320, height: 900});
    await page.goto(new URL("styles.html", file).href);
    const menu = page.getByRole("combobox", {name: "Landscape"});
    assert.equal(await menu.locator("option").count(), 12);
    const title = await page.locator("h1").textContent();
    const composed = title.startsWith("Two layouts");
    const crossed = title.includes("two rendering pipelines");
    const seen = new Set();
    for (let index = 0; index < 12; index++) {
      await menu.selectOption({index});
      const styles = await page.locator("article h2").allTextContents();
      if (composed) {
        assert.deepEqual(styles.sort(), ["Alpine", "Classic", "Field", "Transit"]);
        const captions = await page.locator("article small").allTextContents();
        assert.deepEqual(captions.map(t => t.split(" · ")[0]), ["Folio", "Folio", "Frieze", "Frieze"]);
        if (crossed) {
          const levels = [["Press", "ReportLab"], ["alternative palette", "standard palette"],
            ["diamond stops", "round stops"]];
          if (captions.some(t => t.includes(" preparation"))) {
            levels.push(["atlas preparation", "survey preparation"], ["classic labels", "compositor labels"],
                        ["pdfium", "poppler"]);
          }
          for (const [axis, values] of levels.entries()) {
            assert.deepEqual(captions.map(t => t.split(" · ")[axis + 1]).sort(), [...values, ...values].sort());
          }
        }
      } else {
        assert.deepEqual(styles, ["Field", "Classic", "Transit", "Alpine"]);
      }
      const images = await page.locator("img").evaluateAll(list => Promise.all(list.map(async image => {
        await image.decode();
        return image.src;
      })));
      assert.ok([4, 8].includes(images.length));
      assert.equal(new Set(images).size, images.length);
      for (const link of await page.locator("article a").evaluateAll(list => list.map(a => a.href))) {
        assert.ok(links.includes(link) && link.endsWith("atlas.pdf"));
        seen.add(link);
      }
      if (!index && process.env.REVIEW_STYLES)
        await page.screenshot({path: process.env.REVIEW_STYLES, fullPage: true});
    }
    assert.equal(seen.size, 48);
    await page.setViewportSize({width: 320, height: 900});
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 320);
  }
  assert.deepEqual(errors, []);
  console.log(`Checked local operator tables, ${links.length} links and desktop and phone widths.`);
} finally {
  await browser.close();
}
