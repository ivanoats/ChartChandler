// Disposable synthetic responses only. This test never opens an actual study.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {pathToFileURL} from "node:url";
import {chromium} from "playwright";

const browser = await chromium.launch({executablePath:process.env.CHART_CHROMIUM});
const url = pathToFileURL(process.argv[2]).href;
const errors = [];
async function open(temporary = false) {
  const context = await browser.newContext({viewport:{width:1280, height:800}, offline:true});
  const page = await context.newPage();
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
  const pick = value => get(`input[value="${value}"]`);
  assert(await page.getByText("Results require an answer for every pair. Choose Unsure if undecided.").isVisible());
  assert.equal(await get("#task").textContent(), "Compare </script><img src=x>");
  assert.equal(await get("img").count(), 2);
  const cdp = await page.context().newCDPSession(page);
  async function description(selector) {
    const {root} = await cdp.send("DOM.getDocument");
    const {nodeId} = await cdp.send("DOM.querySelector", {nodeId:root.nodeId, selector});
    const {nodes} = await cdp.send("Accessibility.getPartialAXTree", {nodeId});
    return nodes[0].description.value;
  }
  assert.equal(await description("#left"), "Narrow stream <img src=x>");
  assert.equal(await description("#right"), "Wide stream");
  assert(await get("#left-description").isHidden());
  assert(await pick("left").isDisabled());
  for (const width of [320, 390, 768, 1280]) {
    await page.setViewportSize({width, height:800});
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    const [a,b] = await Promise.all([get("#left").boundingBox(),get("#right").boundingBox()]);
    assert(a.width > 0 && Math.abs(a.width - b.width) < 1 && a.x + a.width < b.x);
  }
  const transforms = () => get("img").evaluateAll(images => images.map(i => i.style.transform));
  const fitted = await transforms();
  for (let i=0; i<6; i++) await get("#more").click();
  assert.equal(await get("#zoom").textContent(), "800%");
  const zoomed = await transforms();
  assert.notDeepEqual(zoomed, fitted);
  const aligned = async () => {
    const [a,b] = await Promise.all([get("#left").boundingBox(),get("#right").boundingBox()]);
    assert(Math.abs((a.y + .1*a.height) - (b.y + .16*b.height)) < 1);
    return [a,b];
  };
  await aligned();
  await get(".frame").last().press("ArrowDown");
  const moved = await transforms();
  assert.notDeepEqual(moved, zoomed);
  for (const key of ["ArrowUp", "ArrowDown"]) {
    await get(".frame").first().evaluate((frame,direction) => {
      for (let i=0; i<150; i++) frame.dispatchEvent(new KeyboardEvent("keydown", {key:direction}));
    }, key);
    const frame = await get(".frame").first().boundingBox();
    for (const map of await aligned()) {
      if (key === "ArrowUp") assert(map.y >= frame.y - 1);
      else assert(map.y + map.height <= frame.y + frame.height + 1);
    }
  }
  await get("#fit").click();
  assert.deepEqual(await transforms(), fitted);
  await get("#more").click();
  await get("#forward").click();
  await page.getByText("Choose one answer", {exact:false}).waitFor();
  assert.equal(await description("#left"), "Wide stream");
  assert.equal(await description("#right"), "Narrow stream <img src=x>");
  assert.deepEqual(await transforms(), fitted);
  const note = "More legible.\n🌲";
  await pick("left").check();
  await get("#note").fill(note);
  const storageKey = `preference-1:${"d".repeat(64)}`;
  // Simulate a phone suspending the page between the regular one-second saves.
  const elapsed = await page.evaluate(key => {
    const saved = () => JSON.parse(localStorage.getItem(key)).data.responses[0].active_ms;
    const before = saved();
    const now = performance.now();
    performance.now = () => now + 250;
    Object.defineProperty(document, "hidden", {value:true, configurable:true});
    document.dispatchEvent(new Event("visibilitychange"));
    delete document.hidden;
    delete performance.now;
    return saved() - before;
  }, storageKey);
  assert(elapsed >= 250);
  await page.reload();
  await page.getByText("Choose one answer", {exact:false}).waitFor();
  assert.match(await get("#notice").textContent(), /Resumed .*1 of 2 answered/);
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
  page.once("dialog", dialog => dialog.dismiss());
  await get("#reset").click();
  assert(await pick("left").isChecked());
  assert.equal(await get("#note").inputValue(), note);

  // Hold the first tab in the background while a second tab edits the same study.
  await page.evaluate(() => {
    Object.defineProperty(document, "hidden", {value:true, configurable:true});
    document.dispatchEvent(new Event("visibilitychange"));
    localStorage.setItem("unrelated", "untouched");
  });
  const secondTab = await page.context().newPage();
  await secondTab.goto(url);
  await secondTab.locator('input[value="right"]').check();
  page.once("dialog", dialog => dialog.accept());
  await get("#reset").click();
  assert(await get("#reset").isDisabled());
  assert.match(await get("#notice").textContent(), /Another tab/);
  const stored = () => secondTab.evaluate(key => JSON.parse(localStorage.getItem(key)), storageKey);
  assert.equal((await stored()).data.responses[0].choice, "right");
  secondTab.once("dialog", dialog => dialog.accept());
  await secondTab.locator("#reset").click();
  await secondTab.getByText("Check each sheet", {exact:false}).waitFor();
  assert.equal(await secondTab.locator("input:checked").count(), 0);
  assert.equal(await secondTab.locator("#note").inputValue(), "");
  assert.equal(await stored(), null);
  assert.equal(await secondTab.evaluate(() => localStorage.getItem("unrelated")), "untouched");
  await secondTab.locator("#note").fill("Starting fresh");
  assert.equal((await stored()).data.responses[0].note, "Starting fresh");
  assert.equal((await stored()).data.responses[1].choice, null);

  const fresh = await open(true);
  await fresh.getByText("Progress only lasts", {exact:false}).waitFor();
  // Even an unanswered sheet has visit and timing data to protect.
  fresh.once("dialog", dialog => dialog.dismiss());
  await restore(fresh, partial);
  const unchanged = (await download(fresh)).responses[0];
  assert.equal(unchanged.choice, null);
  assert.deepEqual(unchanged.pages, [1]);
  // Advance the clock between callbacks so import cannot accidentally charge the
  // currently displayed pair's time to a completed row in the restored file.
  await fresh.evaluate(() => {
    let now = performance.now();
    performance.now = () => { now += 25; return now; };
  });
  fresh.once("dialog", dialog => dialog.accept());
  await restore(fresh, partial);
  await fresh.getByText("Saved responses loaded.").waitFor();
  assert.equal(await fresh.locator("#task").textContent(), "Locate the ford.");
  assert.deepEqual((await download(fresh)).responses[0], first);
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}
