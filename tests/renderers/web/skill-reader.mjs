// Both inputs are disposable synthetic packets. Never open an actual response.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {pathToFileURL} from "node:url";
import {chromium} from "playwright";

const browser = await chromium.launch({executablePath:process.env.CHART_CHROMIUM});
const errors = [];
async function open(path,blocked=false){
  const page = await browser.newPage({viewport:{width:1280,height:800},offline:true});
  page.setDefaultTimeout(6000);
  page.on("pageerror",e => errors.push(e.message));
  page.on("console",m => {if(m.type() === "error") errors.push(m.text());});
  await page.route(/^https?:/,route => {errors.push(route.request().url());return route.abort();});
  if(blocked) await page.addInitScript(() => {
    Object.defineProperty(window,"localStorage",{get(){throw new Error("Blocked");}});
  });
  await page.goto(pathToFileURL(path).href);
  await page.locator("#heading").filter({hasText:/./}).waitFor();
  assert.equal(await page.locator("img").count(),0);
  return page;
}
async function download(page){
  const [file] = await Promise.all([page.waitForEvent("download"),page.click("#save")]);
  const data = JSON.parse(await readFile(await file.path(),"utf8"));
  assert.equal(file.suggestedFilename(),"study-responses-"+data.study.slice(0,12)+".json");
  return data;
}
async function load(page,data,success){
  await page.locator("#file").setInputFiles({
    name:"copy.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(data))
  });
  await page.getByText(success ? "Responses loaded." : /Cannot load this file/).waitFor();
}
async function task(page,trial){
  await page.locator("#start").press("Enter");
  await page.locator("#answers button").first().waitFor();
  assert.equal(await page.textContent("#task"),trial.task);
  assert.equal(await page.locator("img").count(),trial.images.length);
  assert(await page.locator("#save").isHidden());
  assert(await page.locator("#load").isHidden());
  const actual = await page.locator("#answers button").allTextContents();
  const choices = trial.choices.length ? trial.choices : ["Map A","Map B","Both equally","Neither"];
  assert.deepEqual(actual,[...choices,"Unsure"]);
}
async function inspect(page,paired){
  for(const width of [320,390,768,1280]){
    await page.setViewportSize({width,height:800});
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    const [first,second] = await page.locator(".frame").evaluateAll(nodes =>
      nodes.map(node => node.getBoundingClientRect().toJSON()));
    assert(first.width > 0 && first.height > 0);
    if(paired){
      assert(Math.abs(first.width - second.width) < 1);
      assert(width < 720 ? first.bottom < second.top : first.right < second.left);
    }
  }
  const answers = await page.locator("#answers").boundingBox();
  assert(answers.y + answers.height <= 800);
  for(let i=0;i<4;i++) await page.click("#more");
  const transforms = () => page.locator("img").evaluateAll(nodes => nodes.map(i => i.style.transform));
  const zoomed = await transforms();
  const frame = page.locator(".frame").last();
  await frame.press("ArrowRight");
  await frame.press("ArrowDown");
  assert.notDeepEqual(await transforms(),zoomed);
  assert.equal(new Set(await transforms()).size,1);
  await page.click("#fit");
  assert.equal(await page.textContent("#zoom"),"100%");
}

async function exercise(path,mode){
  const page = await open(path);
  const payload = await page.textContent("#packet");
  const {study,trials} = JSON.parse(payload);
  const packetDigest = createHash("sha256").update(payload).digest("hex");
  assert(trials.length >= 2);
  await task(page,trials[0]);
  await inspect(page,mode === "preference");
  // Simulate a long interruption. Hidden time must not count toward the answer.
  const before = await page.evaluate(() => {
    const now = performance.now();
    const jump = ms => {performance.now = () => now+ms;};
    jump(150);
    Object.defineProperty(document,"hidden",{value:true,configurable:true});
    document.dispatchEvent(new Event("visibilitychange"));
    const elapsed = JSON.parse(localStorage.getItem(localStorage.key(0))).elapsed;
    jump(3950);
    delete document.hidden;
    document.dispatchEvent(new Event("visibilitychange"));
    return elapsed;
  });
  assert(before >= 150);
  await page.locator("#answers button").first().press("Space");
  assert.equal(await page.locator("img").count(),0);
  const partial = await download(page);
  const first = partial.answers[0];
  assert.equal(first.ms,before);
  assert.deepEqual(partial,{version:"skill-study-1",study,packet_sha256:packetDigest,answers:[
    {id:trials[0].id,choice:mode === "reading" ? trials[0].choices[0] : "left",ms:first.ms}
  ]});
  await page.reload();
  assert.deepEqual(await download(page),partial);
  for(const invalid of [
    {...partial,packet_sha256:"0".repeat(64)}, {...partial,study:"wrong"}, {...partial,answers:[]}, {...partial,extra:1},
    {...partial,answers:[{...first,choice:"unsure"}]}, {...partial,answers:[first,first]},
    {...partial,answers:[first,{id:trials[1].id,choice:"unknown",ms:20}]},
    {...partial,answers:[first,{id:trials[1].id,choice:"unsure",ms:-1}]}
  ]){
    await load(page,invalid,false);
    assert.deepEqual(await download(page),partial);
  }
  await page.evaluate(() => localStorage.setItem(localStorage.key(0),"{"));
  await page.reload();
  await page.getByText(/Earlier answers could not be restored/).waitFor();
  assert(await page.locator("#start").isDisabled());
  await load(page,{...partial,answers:[]},false);
  assert(await page.locator("#start").isDisabled());
  await load(page,partial,true);
  assert.deepEqual(await download(page),partial);
  const fresh = await open(path,true);
  await fresh.getByText(/Browser storage unavailable/).waitFor();
  await load(fresh,partial,true);
  for(const next of trials.slice(1)){
    await task(fresh,next);
    await fresh.getByRole("button",{name:"Unsure",exact:true}).click();
  }
  const complete = await download(fresh);
  assert.deepEqual(complete.answers[0],first);
  assert.deepEqual(complete.answers.map(r => r.id),trials.map(t => t.id));
  assert(complete.answers.slice(1).every(r => r.choice === "unsure" && Number.isInteger(r.ms)));
  assert(await fresh.locator("#start").isHidden());
  await load(page,complete,true);
  await page.reload();
  await page.locator("#save").waitFor();
  assert(await page.locator("#start").isHidden());
  assert.deepEqual(await download(page),complete);
}
try{
  await exercise(process.argv[2],"reading");
  await exercise(process.argv[3],"preference");
  assert.deepEqual(errors,[]);
} finally {
  await browser.close();
}
