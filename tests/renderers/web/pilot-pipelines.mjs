// Operator controls change one attribute at a time across the matched proofs.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {pathToFileURL} from "node:url";
import {chromium} from "playwright";

assert.ok(process.argv[2], "Supply the local pipeline comparison page");
const file = pathToFileURL(process.argv[2]);
const load = async name => JSON.parse(await readFile(new URL(name, file), "utf8"));
const plan = await load("plan.json"), evidence = await load("evidence.json");
assert.equal(plan.length, 24);
assert.equal(evidence.length, plan.length);
const images = new Map();
for (const [index, row] of evidence.entries()) {
  const {binding} = row;
  const brief = plan[index];
  assert.equal(row.brief, brief.id);
  assert.equal(binding.spec_sha256, brief.spec_sha256);
  assert.equal(row.worker_state, "BLOCKED");
  assert.equal(row.model_calls + row.cost_usd, 0);
  assert.deepEqual(row.sheets, ["page-01.png"]);
  const folder = new URL(`registry/${binding.job_id}/attempts/${binding.attempt_id}/artifacts/`, file);
  for (const name of ["page-01.png", "atlas.pdf"]) {
    const bytes = await readFile(new URL(name, folder));
    assert.equal(createHash("sha256").update(bytes).digest("hex"), binding.artifacts[name]);
  }
  images.set(new URL(row.sheets[0], folder).href, {brief, pdf: new URL("atlas.pdf", folder).href});
}
assert.equal(images.size, 24);
const browser = await chromium.launch({executablePath: process.env.CHART_CHROMIUM,
  args: ["--disable-background-networking"]});
try {
  const page = await browser.newPage({serviceWorkers:"block", viewport:{width:1440,height:920}});
  const errors = [], seen = new Set();
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/*", route => {
    const src = route.request().url();
    if (src === file.href || images.has(src)) return route.continue();
    errors.push(src);
    return route.abort();
  });
  await page.goto(file.href);
  const axes = {pipeline:["reportlab","press"], inks:["standard","alternative"], symbols:["round","diamond"]};
  for (const [axis,levels] of Object.entries(axes)) {
    await page.selectOption("#axis", axis);
    assert.equal(await page.locator("#"+axis).isVisible(), false);
    const [a,b] = Object.keys(axes).filter(k=>k!==axis);
    for (const profile of ["survey","heath","ink"]) {
      await page.selectOption("#profile", profile);
      for (const x of axes[a]) for (const y of axes[b]) {
        await page.selectOption("#"+a,x);
        await page.selectOption("#"+b,y);
        const cards = await page.locator("article").evaluateAll(nodes=>Promise.all(nodes.map(async card=>{
          const image = card.querySelector("img");
          await image.decode();
          return {src:image.src, full:image.closest("a").href, pdf:card.querySelector("header a").href,
                  heading:card.querySelector("h2").textContent.toLowerCase()};
        })));
        assert.equal(cards.length, 2);
        for (const [i,card] of cards.entries()) {
          assert.equal(card.heading,levels[i]);
          const {brief,pdf} = images.get(card.src);
          assert.equal(card.src,card.full);
          assert.equal(card.pdf,pdf);
          const values = {[a]:x,[b]:y,[axis]:levels[i]};
          assert.equal(brief.id,[profile,values.pipeline,values.inks,values.symbols].join("-"));
          for (const key in values) assert.equal(brief.request[key],values[key]);
          seen.add(card.src);
        }
        if (process.env.REVIEW_SCREEN && profile==="survey" && x===axes[a][0] && y===axes[b][1])
          await page.screenshot({path:process.env.REVIEW_SCREEN+"-"+axis+".png",fullPage:true});
      }
    }
    await page.setViewportSize({width:320,height:800});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),320);
    await page.setViewportSize({width:1440,height:920});
  }
  assert.deepEqual(errors,[]);
  assert.equal(seen.size,24);
  console.log("Verified 36 one-factor comparisons, 24 PDF and PNG pairs, and narrow layouts.");
} finally {
  await browser.close();
}
