// Run on a private guided rehearsal. Never send the operator files to a web server.
import assert from "node:assert/strict";
import {readFile,stat} from "node:fs/promises";
import {pathToFileURL} from "node:url";
import {chromium} from "playwright";

const file = pathToFileURL(process.argv[2]);
const data = JSON.parse(await readFile(new URL("diversity.json", file), "utf8"));
assert.equal(data.version, "s13-operator-2");
assert.equal(data.accepted, false);
assert.equal(data.groups.length, 12);
assert.equal(Object.keys(data.editions).length, 48);
const browser = await chromium.launch({executablePath: process.env.CHART_CHROMIUM,
  args: ["--disable-background-networking"]});
try {
  const page = await browser.newPage({serviceWorkers: "block"});
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.href === file.href || (url.protocol === "file:" &&
        url.pathname.includes("/operator/registry/") && url.pathname.endsWith(".png"))) {
      return route.continue();
    }
    errors.push(url.protocol);
    return route.abort();
  });
  await page.goto(file.href);
  assert.equal(await page.locator("script,iframe,input,form").count(), 0);
  assert.equal(await page.locator("nav a").count(), 12);
  assert.equal(await page.locator("section").count(), 12);
  for (const [i, group] of data.groups.entries()) {
    const area = page.locator("section").nth(i);
    assert.equal(await area.locator("tbody tr").count(), 6);
    assert.equal(await area.locator("tr.close").count(), group.pairs.filter(p => p.close).length);
    assert.ok((await area.innerText()).includes(group.effective_designs + " effective designs"));
    const links = await area.locator(".sheets a").evaluateAll(list => list.map(a => a.href));
    assert.equal(links.length, 4);
    for (const [j,link] of links.entries()) {
      const candidate = data.editions[group.candidates[j]];
      assert.ok(link.endsWith("/operator/registry/" + candidate.render + "/atlas.pdf"));
      assert.ok((await stat(new URL(link))).isFile());
    }
  }
  await page.locator("img").evaluateAll(images => Promise.all(images.map(img => {
    img.loading = "eager";
    return img.decode();
  })));
  for (const width of [1320, 390, 320]) {
    await page.setViewportSize({width, height: 960});
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);
    if (process.env.REVIEW_SCREEN && width !== 320)
      await page.screenshot({path: process.env.REVIEW_SCREEN + width + ".png"});
  }
  await page.locator("nav a").last().click();
  assert.ok(page.url().endsWith("#brief-12"));
  assert.deepEqual(errors, []);
  console.log("Operator view passed on desktop and mobile. Checked 48 local sheets and PDFs and 72 pairs.");
} finally {
  await browser.close();
}
