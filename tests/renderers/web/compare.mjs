import assert from "node:assert/strict";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {chromium} from "playwright";

const browser=await chromium.launch({executablePath:process.env.CHART_CHROMIUM,args:["--disable-background-networking"]});
try{
  const p=await browser.newPage({viewport:{width:1360,height:900}, serviceWorkers:"block"});
  p.setDefaultTimeout(5000);
  const errors=[];
  p.on("pageerror",e=>errors.push(e.message));
  p.on("console",m=>{if(m.type()==="error")errors.push(m.text())});
  await p.route(/^https?:/,r=>{errors.push(r.request().url());return r.abort()});
  await p.goto(pathToFileURL(resolve(process.argv[2])).href);
  const $=selector=>p.locator(selector), click=id=>$("#"+id).click();
  const snap=async n=>{
    if(process.env.COMPARE_SCREEN)await p.screenshot({path:process.env.COMPARE_SCREEN+"-"+n+".png",fullPage:true});
  };
  const ready=async()=>{
    await p.waitForFunction(()=>document.querySelector("#status").textContent==="");
    const boxes=await p.locator("img").evaluateAll(imgs=>imgs.map(img=>{
      const a=img.getBoundingClientRect(),b=img.parentNode.getBoundingClientRect();
      return [a.width,a.height,a.x-b.x,a.y-b.y];
    }));
    assert.equal(boxes.length,2);
    assert(boxes[0][0]>0&&boxes[0][1]>0);
    assert(boxes[0].every((n,i)=>Math.abs(n-boxes[1][i])<1),JSON.stringify(boxes));
    return boxes[0];
  };
  const first=await ready();
  assert.deepEqual(errors,[]);
  await snap("pair");
  const left=$("#left"), right=$("#right");
  const box=await left.boundingBox();
  assert(first[0]<=box.width+1&&first[1]<=box.height+1);
  await left.press("+");
  assert((await ready())[0]>first[0]);
  const x=(await ready())[2];
  await right.press("ArrowRight");
  assert((await ready())[2]<x);
  await right.press("0");
  assert.deepEqual(first,await ready());
  await click("next");await ready();assert.equal(await $("#pick").inputValue(),"proof/print/page-01.png");
  await click("prev");await ready();assert.equal(await $("#pick").inputValue(),"joined.png");
  const n=await $("#pick option").count();
  assert(n>=9);
  for(let index=1;index<n;index++){
    await $("#pick").selectOption({index});await ready();
    if(index===5)await snap("east");
  }
  await $("#pick").selectOption({index:0});await ready();
  await click("swipe");
  assert.equal(await $("#swipe").getAttribute("aria-pressed"),"true");
  await $("#split").press("ArrowRight");
  assert((await right.evaluate(e=>getComputedStyle(e).clipPath)).includes("51%"));
  await snap("swipe");
  await click("gray");
  assert.match(await $("#left img").evaluate(e=>getComputedStyle(e).filter),/grayscale/);
  await click("gray");
  for(const [width,height] of [[1024,768],[768,1024],[844,390],[390,844],[320,640]]){
    await p.setViewportSize({width,height});
    for(const mode of ["swipe","pair"]){
      await click(mode);
      await p.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
      if(width===390||width===320)await snap(mode+width);
      assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),mode+" overflow at "+width);
      await ready();
    }
  }
  assert.deepEqual(errors,[]);
  console.log("Offline comparison passed for "+n+" views, synchronized zoom and pan, keyboard slider, grayscale, and screen widths 320–1360 px.");
}finally{await browser.close()}
