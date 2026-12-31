// Read an exported review offline. Download synthetic answers in memory only.
import assert from "node:assert/strict";
import {access, readFile} from "node:fs/promises";
import {resolve} from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {chromium} from "playwright";

assert.ok(process.argv[2], "Pass a local human review directory");
const root = resolve(process.argv[2]);
const json = async file => JSON.parse(await readFile(resolve(root, file), "utf8"));
const template = await json("template.json");
const spec = await json("spec.json");
const count = (spec.reviewed_proposal ?? JSON.parse(spec.restrictions.at(-1))).page_count;
const browser = await chromium.launch({executablePath: process.env.CHART_CHROMIUM});
try {
  const page = await browser.newPage({viewport: {width: 1320, height: 900}});
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", message => { if (message.type() === "error") errors.push(message.text()); });
  await page.route("**/*", route => {
    if (route.request().url().startsWith("file:")) return route.continue();
    errors.push(route.request().url());
    return route.abort();
  });
  await page.goto(pathToFileURL(resolve(root, "review.html")).href);
  for (const href of await page.locator("a").evaluateAll(links => links.map(a => a.href))) {
    const path = fileURLToPath(href);
    assert.ok(path.startsWith(root + "/"));
    await access(path);
  }
  assert.equal(await page.locator("h1").textContent(), spec.title);
  if (process.env.REVIEW_SCREEN) await page.screenshot({path: process.env.REVIEW_SCREEN + ".png"});
  if (template.binding.medium === "print") {
    assert.equal(await page.locator("img").count(), count);
    for (let i = 0; i < count; i++) {
      await page.locator(".sheet").nth(i).click();
      const image = page.locator("img:visible");
      await image.evaluate(img => img.decode());
      assert.equal(await image.getAttribute("src"), "artifacts/page-" + String(i+1).padStart(2,"0") + ".png");
    }
  } else {
    const atlas = page.frameLocator("iframe");
    for (let i = 1; i <= count; i++) {
      assert.equal(await atlas.locator("#sheet").textContent(), i + " / " + count);
      if (i < count) await atlas.locator("#next").click();
    }
  }
  await page.evaluate(() => document.querySelectorAll("details").forEach(d => d.open = true));
  for (const width of [320, 1320]) {
    await page.setViewportSize({width, height: 900});
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  }
  const field = key => page.locator('[name="' + key + '"]');
  const valid = () => page.locator("form").evaluate(form => form.checkValidity());
  assert.equal(await valid(), false);
  assert.equal(await page.locator("input:checked").count(), 0);
  if (!template.repeat) assert.equal(await page.locator("[value=approve]").isDisabled(), true);
  async function downloadJSON(selector, name) {
    const [download] = await Promise.all([page.waitForEvent("download"), page.locator(selector).click()]);
    assert.equal(download.suggestedFilename(), name);
    const stream = await download.createReadStream();
    const chunks = [];
    for await (const chunk of stream) chunks.push(chunk);
    await download.delete();
    return JSON.parse(Buffer.concat(chunks));
  }
  const note = "  Some unfinished text…\n";
  await field("cartographic_craft").fill(note);
  await page.locator("[value=repair]").check();
  await field("revision").fill("Move the symbol");
  const saved = await downloadJSON("#save-notes", "review-notes.json");
  assert.equal(saved.version, "human-review-notes-1");
  assert.equal(saved.review_version, template.version);
  assert.deepEqual(saved.binding, template.binding);
  assert.deepEqual(saved.repeat, template.repeat);
  assert.ok(!("decision" in saved));
  async function restore(data, status) {
    await page.locator("#notes-status").evaluate(el => el.textContent = "");
    const text = typeof data === "string" ? data : JSON.stringify(data, null, 2);
    const [picker] = await Promise.all([page.waitForEvent("filechooser"), page.click("#resume-notes")]);
    await picker.setFiles({name:"review-notes.json", mimeType:"application/json", buffer:Buffer.from(text)});
    await page.getByText(status, {exact:false}).waitFor();
  }
  await field("reason").fill("Keep this observation");
  await restore(saved, "Your current work is intact");
  assert.equal(await field("reason").inputValue(), "Keep this observation");
  await page.reload();
  for (const bad of ["{", template, {...saved,decision:"approve"}, {...saved,review_version:"invalid"},
                     {...saved,binding:{...saved.binding, candidate_sha256:"invalid"}},
                     {...saved,repeat:saved.repeat ? null : saved.binding},
                     {...saved,notes:{...saved.notes, revision:1}}]) {
    await restore(bad, "Could not restore notes");
    assert.equal(await field("cartographic_craft").inputValue(), "");
  }
  await restore(saved, "Notes restored.");
  assert.equal(await field("cartographic_craft").inputValue(), note);
  assert.equal(await page.locator("input:checked").count(), 0);
  await page.locator("[value=repair]").check();
  assert.equal(await field("revision").inputValue(), "Move the symbol");
  await field("revision").fill("");
  const expected = structuredClone(template);
  for (const key of Object.keys(template.dimensions)) {
    expected.dimensions[key] = "Synthetic sheet 1 · " + key;
    await field(key).fill(expected.dimensions[key]);
  }
  await page.locator("[value=repair]").check();
  await field("reason").fill("Synthetic exercise only");
  assert.equal(await valid(), false);
  const request = "Move the label on sheet 1. <control> & details";
  await field("revision").fill(request);
  for (const text of ["  ", "TBD", "-", "a".repeat(1025)]) {
    await field("reason").fill(text);
    assert.equal(await valid(), false);
  }
  expected.reason = "Synthetic browser test only";
  await field("reason").fill(expected.reason);
  for (const choice of ["repair", "reject", "approve"]) {
    const radio = page.locator("[value=" + choice + "]");
    if (await radio.isDisabled()) continue;
    await radio.check();
    assert.equal(await valid(), true);
    expected.decision = choice;
    expected.revision = choice === "repair" ? request : "";
    assert.deepEqual(await downloadJSON("form button", "decision.json"), expected);
  }
  assert.deepEqual(errors, []);
  console.log(template.binding.medium, count, "sheets, offline rendering, validation and exact decision bindings passed");
} finally {
  await browser.close();
}
