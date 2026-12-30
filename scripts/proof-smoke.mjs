import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {join} from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {chromium} from "playwright";

const dir = process.argv[2];
const browser = await chromium.launch({executablePath:process.env.CHART_CHROMIUM});
try {
  const page = await browser.newPage({viewport:{width:1200,height:950}});
  const errors = [];
  page.on("pageerror", error=>errors.push(error.message));
  page.on("console", message=>{ if(message.type()==="error") errors.push(message.text()); });
  await page.goto(pathToFileURL(join(dir,"review.html")).href);
  assert.equal(await page.locator("fieldset").count(),9);
  assert.equal(await page.locator("img").evaluateAll(items=>items.filter(i=>i.naturalWidth===1875).length),3);
  const form=JSON.parse(readFileSync(join(dir,"review.json")));
  const diagnostic=form.jobs.some(job=>job.pending);
  assert.equal(await page.locator("#decision").isVisible(),!diagnostic);
  if (diagnostic) {
    assert.equal(await page.locator("#decision option").count(),0);
    await page.click("summary");
    const links=await page.locator("#runs a").evaluateAll(items=>items.map(a=>a.href));
    assert.equal(links.length,24);
    for(const href of links) assert.equal(JSON.parse(readFileSync(fileURLToPath(href))).version,"0.3");
    for(const width of [320,390,1200]){
      await page.setViewportSize({width,height:950});
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    }
    await page.locator("#checkpoints").screenshot({path:"runs/worker-checkpoints.png"});
  }
  await page.screenshot({path:diagnostic?"runs/worker-proof.png":"runs/review-screen.png"});
  await page.check("#gray");
  assert.equal(await page.locator("img").first().evaluate(img=>getComputedStyle(img).filter),"grayscale(1)");
  const download = page.waitForEvent("download",{timeout:5000});
  await page.click("#download");
  const file = await (await download).path();
  const blank = JSON.parse(readFileSync(file));
  assert.deepEqual(blank, JSON.parse(readFileSync(join(dir,"review.json"))));
  assert.equal(blank.owner_decision,"");
  if (diagnostic) {
    await page.fill("#visual_hierarchy_notes","Check the crossing");
    const notes=page.waitForEvent("download",{timeout:5000});
    await page.click("#download");
    const changed=JSON.parse(readFileSync(await (await notes).path()));
    assert.equal(changed.dimensions.visual_hierarchy.notes,"Check the crossing");
    assert.equal(changed.owner_decision,"");
    assert.deepEqual(changed.jobs,form.jobs);
  }
  assert.deepEqual(errors,[]);
  console.log("Three print proofs, grayscale and unsigned JSON round trip verified.");
} finally { await browser.close(); }
