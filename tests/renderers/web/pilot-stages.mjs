// Check the operator's matched sheets against the actual immutable job outputs.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {pathToFileURL} from "node:url";
import {chromium} from "playwright";

assert.ok(process.argv[2], "Supply the local stage comparison page");
const file = pathToFileURL(process.argv[2]);
const load = async name => JSON.parse(await readFile(new URL(name, file), "utf8"));
const plan = await load("plan.json"), records = await load("evidence.json");
assert.equal(plan.length, 16);
assert.equal(records.length, 16);
const images = new Map();
for (const [index, brief] of plan.entries()) {
  const row = records[index], {binding} = row;
  assert.equal(row.brief, brief.id);
  assert.equal(binding.spec_sha256, brief.spec_sha256);
  assert.equal(row.worker_state,"BLOCKED");
  assert.equal(row.model_calls + row.cost_usd, 0);
  const folder = new URL(`registry/${binding.job_id}/attempts/${binding.attempt_id}/artifacts/`, file);
  for (const name of [...row.sheets, "atlas.pdf"]) {
    const url = new URL(name, folder);
    const hash = createHash("sha256").update(await readFile(url)).digest("hex");
    assert.equal(hash, binding.artifacts[name]);
    if (name.endsWith(".png")) images.set(url.href, {brief, pdf:new URL("atlas.pdf",folder).href,
      source:binding.artifacts["atlas.pdf"], hash});
  }
}
assert.equal(images.size,24);
const browser = await chromium.launch({executablePath:process.env.CHART_CHROMIUM,
  args:["--disable-background-networking"]});
try {
  const page = await browser.newPage({serviceWorkers:"block", viewport:{width:1440,height:960}});
  const errors = [], seen = new Set();
  page.on("pageerror",error=>errors.push(error.message));
  await page.route("**/*", route=>{
    const src = route.request().url();
    if(src===file.href || images.has(src))return route.continue();
    errors.push(src);
    return route.abort();
  });
  await page.goto(file.href);
  const axes = {preparation:["atlas","survey"],lettering:["classic","compositor"],rasterizer:["pdfium","poppler"]};
  const screen = process.env.REVIEW_SCREEN;
  const sheets = ["overview-01","series-01","series-02"];
  const select = (name,value)=>page.selectOption("#"+name,value);
  const inspect = ()=>page.locator("article").evaluateAll(nodes=>Promise.all(nodes.map(async n=>{
    const img = n.querySelector("img");
    await img.decode();
    return {source:img.src, title:n.querySelector("h2").textContent.toLowerCase(),
      links:[...n.querySelectorAll("a")].map(a=>a.href)};
  })));
  await inspect();
  if(screen)await page.screenshot({path:screen+"-labels.png",fullPage:true});
  for(const [axis,levels] of Object.entries(axes)){
    await select("axis",axis);
    assert.equal(await page.locator("#"+axis).isVisible(),false);
    const [a,b]=Object.keys(axes).filter(k=>k!==axis);
    for(const sheet of sheets){
      await select("sheet",sheet);
      const [family,index]=sheet.split("-");
      for(const x of axes[a])for(const y of axes[b]){
        await select(a,x);
        await select(b,y);
        const cards=await inspect();
        assert.equal(cards.length,2);
        const rows=cards.map(card=>images.get(card.source));
        for(const [i,card] of cards.entries()){
          const {brief,pdf}=rows[i];
          assert.equal(card.title,levels[i]);
          assert.deepEqual(card.links,[card.source,pdf]);
          assert.ok(card.source.endsWith("page-"+index+".png"));
          assert.equal(brief.request.layout,family);
          assert.equal(brief.request[axis],levels[i]);
          assert.equal(brief.request[a],x);
          assert.equal(brief.request[b],y);
          seen.add(card.source);
        }
        assert.deepEqual({...rows[0].brief.request,[axis]:levels[1]},rows[1].brief.request);
        if(axis==="rasterizer"){
          assert.equal(rows[0].source,rows[1].source);
          assert.notEqual(rows[0].hash,rows[1].hash);
        }
      }
    }
  }
  assert.equal(seen.size,24);
  await select("sheet","overview-01");
  await inspect();
  await page.locator(".window").first().click();
  const offsets = ()=>page.locator("img").evaluateAll(list=>list.map(img=>{
    if(img.width!==img.naturalWidth)throw Error("Expected native resolution");
    return [img.offsetLeft,img.offsetTop];
  }));
  const before=await offsets();
  assert.deepEqual(before[0],before[1]);
  await page.keyboard.press("ArrowRight");
  const after=await offsets();
  assert.deepEqual(after[0],after[1]);
  assert.ok(after[0][0]<before[0][0]);
  if(screen)await page.screenshot({path:screen+"-raster.png",fullPage:true});
  await page.keyboard.press("Escape");
  assert.equal(await page.locator("#detail").getAttribute("aria-pressed"),"false");
  await page.setViewportSize({width:320,height:800});
  for(const sheet of sheets){
    await select("sheet",sheet);
    await inspect();
    for(let i=0;i<2;i++){
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),320);
      await page.locator("#detail").click();
    }
  }
  assert.deepEqual(errors,[]);
  console.log("Verified 36 matched comparisons, 24 sheets, raster PDF identity, synchronized zoom and narrow widths.");
} finally {
  await browser.close();
}
