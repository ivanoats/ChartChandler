// Inspect only public rehearsal files. No answer key or human submission route.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {pathToFileURL} from "node:url";
import {chromium} from "playwright";

assert.ok(process.argv[2], "Supply the path of the local rehearsal index.html");
const file=pathToFileURL(process.argv[2]);
const deck=JSON.parse(await readFile(new URL("deck.json",file),"utf8"));
assert.equal(deck.version,"s13-deck-1");
assert.equal(deck.items.length,12);
const allowed=new Set([file.href]);
for(const task of deck.items){
  assert.deepEqual(Object.keys(task).sort(),["audience","choices","code","question","scale","sheets","task"]);
  assert.equal(task.choices.length,4);
  for(const sheet of task.sheets){
    assert.match(sheet,/^maps\/[\w-]+\.png$/);
    allowed.add(new URL(sheet,file).href);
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
  assert.equal(await $("header strong").textContent(),"Synthetic rehearsal");
  assert.match(await $("header p").textContent(),/No participants.*No responses collected/);
  assert.equal(await $("form,input,textarea,select,[contenteditable],iframe").count(),0);
  assert.equal(await $("article").count(),12);
  assert.ok(await $("#prev").isDisabled());
  let sheets=0;
  for(const [i,task] of deck.items.entries()){
    const current=$("article:visible");
    assert.equal(await current.count(),1);
    assert.equal(await current.locator("h2").textContent(),task.question);
    assert.equal(await $("#count").textContent(),`Task ${i+1} of 12`);
    assert.ok((await current.locator("small").textContent()).includes(task.code));
    assert.deepEqual(await current.locator("li").allTextContents(),task.choices);
    assert.deepEqual(await current.locator(".detail p").allTextContents(),[task.task,task.audience]);
    assert.equal(await current.locator(".sheet button").count(),task.sheets.length);
    for(const [n,path] of task.sheets.entries()){
      const control=current.locator(".sheet button").nth(n);
      await control.focus();
      await page.keyboard.press("Enter");
      assert.equal(await control.getAttribute("aria-current"),"step");
      const figure=current.locator("figure:visible");
      assert.equal(await figure.count(),1);
      const img=figure.locator("img");
      assert.equal(await img.getAttribute("src"),path);
      await img.evaluate(image=>image.decode());
      assert.ok((await figure.locator("figcaption").textContent()).includes(task.scale.toLocaleString("en-US")));
      assert.equal(await figure.locator(".link").getAttribute("href"),path);
      await page.evaluate(()=>window.scrollTo(0,0));
      if(!i&&!n&&process.env.REVIEW_SCREEN) await page.screenshot({path:process.env.REVIEW_SCREEN+".png"});
      sheets++;
    }
    if(i<11)await page.keyboard.press("ArrowRight");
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
  assert.deepEqual(errors,[]);
  console.log(`Checked 12 local rehearsal tasks and ${sheets} map sheets, including keyboard and narrow layout.`);
}finally{
  await browser.close();
}
