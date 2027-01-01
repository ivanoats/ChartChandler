import assert from "node:assert/strict";
import {chromium} from "playwright";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";

const browser = await chromium.launch({executablePath:process.env.CHART_CHROMIUM});
try {
  const errors=[];
  const page=await browser.newPage({viewport:{width:1360,height:900}});
  page.on("pageerror",e=>errors.push(e.message));
  page.on("console",m=>{if(m.type()==="error")errors.push(m.text())});
  await page.route(/^https?:/,r=>{errors.push(r.request().url());return r.abort()});
  await page.goto(pathToFileURL(resolve(process.argv[2])).href);
  const map=page.locator("#map"), plate=page.locator("#plate"), stops=page.locator(".stop");
  const shot=async name=>{
    if(process.env.GUIDE_SCREEN)await page.screenshot({path:process.env.GUIDE_SCREEN+"-"+name+".png",fullPage:true});
  };
  await shot("wide");
  assert.deepEqual(errors,[]);
  const plan=await page.locator("#guide").evaluate(el=>JSON.parse(el.textContent));
  const transform=()=>plate.evaluate(el=>el.style.transform);
  assert(await plate.evaluate(img=>img.naturalWidth>0));
  assert.equal(await stops.count(),plan.stops.length);
  const initial=await transform();
  await map.press("+");
  const zoomed=await transform();
  assert.notEqual(initial,zoomed);
  await map.press("ArrowRight");
  assert.notEqual(zoomed,await transform());
  await map.press("0");
  assert.equal(initial,await transform());
  for(const v of ["west","east","full","route"]){
    await page.locator('[data-view="'+v+'"]').click();
    assert.equal(await page.locator("[data-view][aria-pressed=true]").getAttribute("data-view"),v);
    if(v==="full"){
      const width=(await plate.boundingBox()).width;
      const unit=await page.locator("#measure").innerText();
      const scale=Number.parseFloat(unit)*(unit.includes("km")?1000:1);
      assert(Math.abs((await page.locator("#ruler").boundingBox()).width/width*(plan.frames.full[2]-plan.frames.full[0])-scale)<1);
    }
  }
  const img=await plate.boundingBox();
  const [x0,y0,x1,y1]=plan.frames.full;
  const stop=plan.stops[1];
  await page.mouse.click(img.x+(stop.x-x0)/(x1-x0)*img.width,img.y+(y1-stop.y)/(y1-y0)*img.height);
  assert.equal(await stops.nth(1).getAttribute("aria-pressed"),"true");
  for(let i=0;i<plan.stops.length;i++){
    const row=stops.nth(i);
    assert((await row.innerText()).includes(plan.stops[i].name));
    await row.click();
    assert.equal(await row.getAttribute("aria-pressed"),"true");
    assert((await page.locator("#scrub").getAttribute("aria-valuetext")).includes(plan.stops[i].name));
  }
  await shot("stop");
  const scrub=page.locator("#scrub");
  await scrub.press("Home");
  assert.equal(await scrub.inputValue(),"0");
  const pin=page.locator("#pin"), x=(await pin.boundingBox()).x;
  await scrub.press("ArrowRight");
  assert(+await scrub.inputValue()>0);
  assert.notEqual((await pin.boundingBox()).x,x);
  await scrub.press("End");
  assert((await scrub.getAttribute("aria-valuetext")).includes(plan.stops.at(-1).name));
  await page.locator("summary").click();
  assert(await page.locator(".legend").isVisible());
  await page.locator("summary").click();
  await stops.first().click();
  await map.press("0");
  const accessibility = plan.profile_note ? await page.context().newCDPSession(page) : null;
  for(const [width,height] of [[1360,900],[1024,768],[768,844],[390,844],[320,740],[1920,640]]){
    await page.setViewportSize({width,height});
    await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
    if(width===390)await shot("mobile");
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    if(plan.profile_note){
      const caption=page.locator("#profile-caption");
      const text=await caption.innerText();
      assert(await caption.isVisible());
      assert(text.includes(plan.profile_note));
      assert.match(await scrub.getAttribute("aria-describedby"),/\bprofile-caption\b/);
      const {nodes}=await accessibility.send("Accessibility.getFullAXTree");
      const slider=nodes.find(n=>n.role?.value==="slider" && n.name?.value==="Distance along trail");
      assert(slider?.description?.value.includes(text),"Missing profile caption in accessibility tree");
      assert.equal(await page.locator(".stop-label").count(),plan.stops.length);
      // Measure the rendered trace independently of tick padding and axis rounding.
      const slope=await page.locator("#graph polyline").evaluate(line=>{
        const first=line.points.getItem(0),last=line.points.getItem(line.points.numberOfItems-1);
        return (first.y-last.y)/(last.x-first.x);
      });
      const ratio=slope*plan.length_m/(plan.profile.at(-1).elevation_m-plan.profile[0].elevation_m);
      const displayed=Number(text.match(/([\d.]+)×/)?.[1]??1);
      assert(Math.abs(displayed-ratio)<.051,`${width}px: expected ${ratio}, saw ${text}`);
      if(ratio>1.05)assert.match(text,/exaggeration .*steeper/);
      if(ratio<.95)assert.match(text,/compression .*gentler/);
      if(Math.abs(ratio-1)<.05)assert.match(text,/nearly the same scale/);
      if(process.env.GUIDE_SCREEN)await page.locator(".chart").screenshot({
        path:process.env.GUIDE_SCREEN+"-profile-"+width+".png"
      });
    }
  }
  assert.deepEqual(errors,[]);
  console.log("Local guide passed offline load, zoom, pan, fit, both sheets, scale, stop selection, keyboard profile, legend and layout at 320–1920 CSS pixels.");
} finally {await browser.close()}
