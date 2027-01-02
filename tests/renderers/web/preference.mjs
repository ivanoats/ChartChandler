// Disposable synthetic responses only. This test never opens an actual study.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {pathToFileURL} from "node:url";
import {chromium} from "playwright";

const browser = await chromium.launch({executablePath:process.env.CHART_CHROMIUM});
const url = pathToFileURL(process.argv[2]).href;
const errors = [];
async function open(temporary = false) {
  const page = await browser.newPage({viewport:{width:1280, height:800}, offline:true});
  page.setDefaultTimeout(5000);
  page.on("pageerror", e => errors.push(e.message));
  page.on("console", m => {if (m.type() === "error") errors.push(m.text());});
  await page.route(/^https?:/, r => {errors.push(r.request().url()); return r.abort();});
  if (temporary) await page.addInitScript(() => {
    Object.defineProperty(window, "localStorage", {get(){ throw new Error("Storage blocked"); }});
  });
  await page.goto(url);
  await page.getByText("Check each sheet", {exact:false}).waitFor();
  return page;
}
async function download(page, selector="#save") {
  const [file] = await Promise.all([page.waitForEvent("download"), page.locator(selector).click()]);
  assert.equal(file.suggestedFilename(), "preference-responses.json");
  return JSON.parse(await readFile(await file.path(), "utf8"));
}
async function restore(page, data) {
  await page.locator("#file").setInputFiles({
    name:"copy.json", mimeType:"application/json", buffer:Buffer.from(JSON.stringify(data))
  });
}
try {
  const page = await open();
  const get = selector => page.locator(selector);
  const pick = value => get('input[value="' + value + '"]');
  assert.equal(await get("#task").textContent(), "Compare </script><img src=x>");
  assert.equal(await get("img").count(), 2);
  assert(await pick("left").isDisabled());
  for (const width of [320, 390, 768, 1280]) {
    await page.setViewportSize({width, height:800});
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    const [a,b] = await Promise.all([get("#left").boundingBox(),get("#right").boundingBox()]);
    assert(a.width > 0 && Math.abs(a.width - b.width) < 1 && a.x + a.width < b.x);
  }
  const transforms = () => get("img").evaluateAll(images => images.map(i => i.style.transform));
  const fitted = await transforms();
  await get("#more").click();
  const zoomed = await transforms();
  assert.notDeepEqual(zoomed, fitted);
  await get(".frame").last().press("ArrowDown");
  const moved = await transforms();
  assert.notDeepEqual(moved, zoomed);
  assert.equal(moved[0], moved[1]);
  await get("#forward").click();
  await page.getByText("Choose one answer", {exact:false}).waitFor();
  assert.deepEqual(await transforms(), fitted);
  const note = "More legible.\n🌲";
  await pick("left").check();
  await get("#note").fill(note);
  await page.reload();
  await page.getByText("Choose one answer", {exact:false}).waitFor();
  assert(await pick("left").isChecked());
  assert.equal(await get("#sheet").textContent(), "Sheet 2 of 2");
  assert.equal(await get("#note").inputValue(), note);
  const partial = await download(page);
  assert.equal(partial.version, "preference-1");
  assert.equal(partial.study, "d".repeat(64));
  const [first, second] = partial.responses;
  assert(Number.isInteger(first.active_ms) && first.active_ms > 0);
  assert.deepEqual(first, {id:"a".repeat(24), choice:"left", note, active_ms:first.active_ms, pages:[1,2]});
  assert.deepEqual(second, {id:"b".repeat(24), choice:null, note:"", active_ms:0, pages:[]});
  await get("#continue").click();
  await pick("right").check();
  await get("#clear").click();
  assert.equal(await get("input:checked").count(), 0);
  for (const value of ["neither", "unsure", "tie"]) await pick(value).check();
  const complete = await download(page, "#continue");
  assert.deepEqual(complete.responses.map(r => r.choice), ["left","tie"]);
  await get("#prev").click();
  assert(await pick("left").isChecked());
  await restore(page, {...partial, study:"e".repeat(64)});
  await page.getByText("Could not load responses", {exact:false}).waitFor();
  const invalid = {...partial, responses:[{...first, pages:[2]},second]};
  await restore(page, invalid);
  assert.equal((await download(page)).responses[1].choice, "tie");
  page.once("dialog", dialog => dialog.dismiss());
  await restore(page, partial);
  assert.equal((await download(page)).responses[1].choice, "tie");

  const fresh = await open(true);
  await fresh.getByText("Progress only lasts", {exact:false}).waitFor();
  await restore(fresh, partial);
  await fresh.getByText("Saved responses loaded.").waitFor();
  assert.equal(await fresh.locator("#task").textContent(), "Locate the ford.");
  assert.deepEqual((await download(fresh)).responses[0], first);
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}
