// Check a fresh synthetic repair comparison without contacting a server.
import {chromium} from "playwright";
import {pathToFileURL,fileURLToPath} from "node:url";
import {access} from "node:fs/promises";
import assert from "node:assert/strict";

assert.ok(process.argv[2], "Pass the local proposal-trials directory");
const browser = await chromium.launch({executablePath:process.env.CHART_CHROMIUM});
try {
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", e=>errors.push(e.message));
  await page.route("**/*", route=>{
    if (route.request().url().startsWith("file:")) return route.continue();
    errors.push("Unexpected request");
    return route.abort();
  });
  await page.goto(pathToFileURL(process.argv[2]+"/index.html").href);
  const files = await page.locator("a").evaluateAll(links=>links.map(a=>a.href));
  for (const file of files) await access(fileURLToPath(file));
  assert.equal(await page.locator("section").count(), 3);
  assert.equal(await page.locator("img").count(), 10);
  for (const width of [1250,320]) {
    await page.setViewportSize({width,height:1000});
    await page.evaluate(async()=>{
      document.querySelectorAll("details").forEach(d=>d.open=true);
      await Promise.all(Array.from(document.images, image=>image.decode()));
    });
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  }
  assert.deepEqual(errors,[]);
  console.log(files.length,"files checked across three briefs and ten sheet images");
} finally {
  await browser.close();
}
