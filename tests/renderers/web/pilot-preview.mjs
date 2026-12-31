// Only the four practice tasks may contain worked solutions.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {pathToFileURL} from "node:url";
import {chromium} from "playwright";

assert.ok(process.argv[2], "Supply the path of the local rehearsal index.html");
const file=pathToFileURL(process.argv[2]);
const deck=JSON.parse(await readFile(new URL("deck.json",file),"utf8"));
const guided=["s13-deck-3","s13-deck-4","s13-deck-5","s13-deck-6"].includes(deck.version);
const masked=guided || deck.version==="s13-deck-2";
assert.ok(masked || deck.version==="s13-deck-1");
assert.deepEqual(Object.keys(deck).sort(),guided ? ["items","practice","version"] : ["items","version"]);
const examples=guided ? deck.practice : [];
assert.equal(examples.length,guided ? 4 : 0);
const tasks=[...examples,...deck.items];
const cues=/\b(?:folio|frieze|press|pypdf|pdfminer|pdfium|pdftoppm|poppler|compositor|(?:survey|atlas) preparation|(?:diamond|round)[\W_]+(?:symbols|stops)|(?:alternative|standard)[\W_]+(?:inks|palette))\b|chart[\W_]*chandler|qgis|reportlab|pymupdf|maplibre|deterministic|single[\W_]*agent|specialized[\W_]*(no|with)[\W_]*critic|professional[\W_]*reference|atlas-(survey|ink|heath)-v1|operator\/|spec_sha256|candidate_hash|\b(?:classic|transit|alpine|field)\s+(?:edition|treatment|style)\b|sim-\d+/i;
if(masked){
  assert.doesNotMatch(JSON.stringify(deck),cues);
  assert.doesNotMatch(await readFile(file,"utf8"),cues);
  assert.equal(new Set(tasks.map(task=>task.code)).size,tasks.length);
}
// A matching image hash can still include the writer name in a PNG chunk.
function checkReaderPng(bytes){
  assert.equal(bytes.subarray(0,8).toString("hex"),"89504e470d0a1a0a");
  const chunks=[];
  let offset=8;
  while(offset<bytes.length){
    const size=bytes.readUInt32BE(offset);
    const name=bytes.toString("latin1",offset+4,offset+8);
    if(name==="pHYs"){
      assert.equal(size,9);
      assert.equal(bytes.readUInt32BE(offset+8),11811); // 300 dpi in pixels per metre
      assert.equal(bytes.readUInt32BE(offset+12),11811);
      assert.equal(bytes[offset+16],1);
    }
    chunks.push(name);
    offset+=size+12;
  }
  assert.equal(offset,bytes.length);
  assert.match(chunks.join(" "),/^IHDR pHYs (?:IDAT )+IEND$/,"Unexpected reader PNG metadata");
}

const fingerprints=new Set();
assert.equal(deck.items.length,12);
const allowed=new Set([file.href]);
for(const [i,task] of tasks.entries()){
  const permitted=["audience","choices","code","question","scale","sheets","task"];
  if(i<examples.length){
    permitted.push("solution");
    assert.ok(task.solution.trim());
  }
  assert.deepEqual(Object.keys(task).sort(),permitted.sort());
  assert.equal(task.choices.length,4);
  assert.ok(task.sheets.length>=1 && task.sheets.length<=3);
  for(const [index,sheet] of task.sheets.entries()){
    assert.match(sheet,/^maps\/[\w-]+\.png$/);
    const url=new URL(sheet,file);
    if(masked){
      assert.match(task.code,/^[a-f0-9]{16}$/);
      assert.equal(sheet,`maps/${task.code}-${String(index+1).padStart(2,"0")}.png`);
      const bytes=await readFile(url);
      if(["s13-deck-5","s13-deck-6"].includes(deck.version))checkReaderPng(bytes);
      const digest=createHash("sha256").update(bytes).digest("hex");
      assert.ok(!fingerprints.has(digest),"Repeated sheet in the same order");
      fingerprints.add(digest);
    }
    allowed.add(url.href);
  }
}
const browser=await chromium.launch({executablePath:process.env.CHART_CHROMIUM,
  args:["--disable-background-networking"]});
try{
  const page=await browser.newPage({serviceWorkers:"block",viewport:{width:1320,height:910}});
  page.setDefaultTimeout(4000);
  const errors=[];
  page.on("pageerror",error=>errors.push(error.message));
  page.on("console",message=>{if(message.type()==="error")errors.push(message.text())});
  page.on("dialog",async d=>{errors.push("Unexpected dialog");await d.dismiss()});
  await page.context().routeWebSocket("**/*",socket=>{errors.push("WebSocket");return socket.close()});
  await page.context().route("**/*",route=>{
    if(allowed.has(route.request().url()))return route.continue();
    errors.push(route.request().url());
    return route.abort();
  });
  await page.goto(file.href);
  const $=key=>page.locator(key);
  if(masked){
    assert.equal(await $("header h1").textContent(),"Map reading");
    assert.doesNotMatch(await page.content(),cues);
    assert.doesNotMatch(await $("body").textContent(),cues);
  }
  assert.match(await $("footer").textContent(),/Fictional geography.*Do not use for navigation/);
  assert.equal(await $("header strong").textContent(),"Synthetic rehearsal");
  assert.match(await $("header p").textContent(),/No participants.*No responses collected/);
  assert.equal(await $("form,input,textarea,select,[contenteditable],iframe").count(),0);
  assert.equal(await $("article").count(),tasks.length);
  assert.equal(await $("article:not(.practice) details").count(),0);
  assert.equal(await $("article.practice details").count(),examples.length);
  if(guided){
    assert.equal(await $("#count").textContent(),"Practice 1 of 4");
    assert.ok(await $("#lesson").isVisible());
    assert.ok(await $("#skip").isEnabled());
    await $("#skip").click();
    assert.equal(await $("#count").textContent(),"Task 1 of 12");
    assert.ok(await $("#lesson").isHidden());
    await page.keyboard.press("ArrowLeft");
    assert.equal(await $("#count").textContent(),"Task 1 of 12");
    assert.ok(await $("article:visible h2").evaluate(el=>el===document.activeElement));
    await page.reload();
    await $(".sequence button").nth(2).click();
    assert.equal(await $("#count").textContent(),"Practice 3 of 4");
    await $("#prev").click();
    await page.keyboard.press("ArrowLeft");
    assert.equal(await $("#count").textContent(),"Practice 1 of 4");
  }
  assert.ok(await $("#prev").isDisabled());
  let sheets=0;
  for(const [index,task] of tasks.entries()){
    const practice=index<examples.length;
    const i=practice ? index : index-examples.length;
    const label=(practice ? "Practice " : "Task ")+(i+1);
    const current=$("article:visible");
    assert.equal(await current.count(),1);
    assert.equal(await $("#prev").isEnabled(),i>0);
    assert.equal(await $("#next").isEnabled(),index<tasks.length-1);
    assert.equal(await $(".sequence button[aria-current]").getAttribute("aria-label"),label);
    assert.equal(await current.locator("h2").textContent(),task.question);
    assert.equal(await $("#count").textContent(),label+" of "+(practice ? 4 : 12));
    if(practice){
      assert.ok(await $("#lesson").isVisible());
      const solution=current.locator(".explanation");
      const control=current.locator("summary");
      assert.equal(await control.innerText(),"Show worked answer");
      assert.ok(await solution.isHidden());
      await control.focus();
      await page.keyboard.press("Enter");
      assert.ok(await solution.isVisible());
      assert.equal(await solution.textContent(),task.solution);
      assert.equal(await control.innerText(),"Hide worked answer");
      await control.click();
      assert.ok(await solution.isHidden());
    }else if(guided){
      assert.ok(await $("#lesson").isHidden());
      assert.equal(await $(".answer:visible").count(),0);
      for(const example of examples)assert.ok(!(await current.textContent()).includes(example.solution));
    }
    assert.ok((await current.locator("small").textContent()).includes(task.code));
    assert.deepEqual(await current.locator("li").allTextContents(),task.choices);
    assert.deepEqual(await current.locator(".detail p").allTextContents(),[task.task,task.audience]);
    assert.equal(await current.locator(".sheet button").count(),task.sheets.length);
    for(const [n,path] of task.sheets.entries()){
      const control=current.locator(".sheet button").nth(n);
      assert.ok(await control.isEnabled());
      await control.focus();
      await page.keyboard.press("Enter");
      assert.equal(await control.getAttribute("aria-current"),"step");
      const figure=current.locator("figure:visible");
      assert.equal(await figure.count(),1);
      const img=figure.locator("img");
      assert.equal(await img.getAttribute("src"),path);
      assert.equal(await figure.locator("a").first().getAttribute("href"),path);
      await img.evaluate(image=>image.decode());
      assert.ok((await figure.locator("figcaption").textContent()).includes(task.scale.toLocaleString("en-US")));
      assert.equal(await figure.locator(".link").getAttribute("href"),path);
      await page.evaluate(()=>window.scrollTo(0,0));
      if(!i&&!n&&process.env.REVIEW_SCREEN){
        const suffix=practice ? "-practice" : "";
        await page.screenshot({path:process.env.REVIEW_SCREEN+suffix+".png"});
      }
      sheets++;
    }
    if(practice&&i===examples.length-1){
      assert.equal(await $("#next").textContent(),"Begin tasks →");
      await page.keyboard.press("ArrowRight");
      assert.equal(await $("#count").textContent(),"Practice 4 of 4");
      await $("#next").click();
      assert.ok(await $("article:visible h2").evaluate(el=>el===document.activeElement));
    }else if(index<tasks.length-1){
      await page.keyboard.press("ArrowRight");
    }
  }
  assert.ok(await $("#next").isDisabled());
  await page.keyboard.press("ArrowLeft");
  assert.equal(await $("#count").textContent(),"Task 11 of 12");
  await $(".sequence button").first().click();
  assert.equal(await $("#count").textContent(),"Task 1 of 12");
  await $("#next").click();
  await $("#prev").click();
  await page.setViewportSize({width:320,height:740});
  if(process.env.REVIEW_SCREEN)await page.screenshot({path:process.env.REVIEW_SCREEN+"-mobile.png",fullPage:true});
  for(let i=0;i<12;i++){
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    if(i<11)await $("#next").click();
  }
  if(guided){
    await page.reload();
    for(let i=0;i<4;i++){
      assert.equal(await $("#count").textContent(),`Practice ${i+1} of 4`);
      await $("article:visible summary").click();
      assert.ok(await $("article:visible .explanation").isVisible());
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      if(!i&&process.env.REVIEW_SCREEN){
        await page.screenshot({path:process.env.REVIEW_SCREEN+"-practice-mobile.png",fullPage:true});
      }
      await $("#next").click();
      assert.equal(await $("details[open]").count(),0);
    }
    assert.equal(await $("#count").textContent(),"Task 1 of 12");
    assert.deepEqual(await page.evaluate(()=>[localStorage.length,sessionStorage.length]),[0,0]);
  }
  assert.deepEqual(errors,[]);
  console.log(`Checked ${examples.length} practice and 12 main tasks on ${sheets} sheets, keyboard and narrow layouts.`);
}finally{
  await browser.close();
}
