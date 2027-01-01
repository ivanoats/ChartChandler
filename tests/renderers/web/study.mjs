// Run from project root with the candidate HTML path. Offline inspection only.
import {chromium} from "playwright";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import assert from "node:assert/strict";
const browser = await chromium.launch({executablePath:process.env.CHART_CHROMIUM});
try {
  const page = await browser.newPage({viewport:{width:1360,height:900}});
  const errors = [];
  page.on("pageerror",e=>errors.push(e.message));
  page.on("console",m=>{if(m.type()==="error")errors.push(m.text())});
  await page.route(/^https?:/,r=>{errors.push(r.request().url());return r.abort()});
  await page.goto(pathToFileURL(resolve(process.argv[2])).href);
  assert(await page.locator("img").evaluateAll(images=>images.every(img=>img.naturalWidth>0)));
  const frame = page.locator("#frame"), left = page.locator("#first"), divider = page.locator("#divider");
  const transform = image=>image.evaluate(el=>el.style.transform);
  const full = await transform(left);
  if (process.env.STUDY_SCREEN) await page.screenshot({path:process.env.STUDY_SCREEN,fullPage:true});
  await page.keyboard.press("3");
  assert.equal(await left.getAttribute("src"),"night.png");
  await page.locator("#more").click();
  await frame.focus();
  await page.keyboard.press("ArrowDown");
  const changed = await transform(left);
  assert.notEqual(changed,full);
  await page.locator("#pair").click();
  await page.locator("#second").selectOption("0");
  assert.equal(await page.locator("#right").getAttribute("src"),"survey.png");
  await page.locator(".choice").nth(0).click();
  assert.equal(await page.locator("#right").getAttribute("src"),"night.png");
  assert.equal(await transform(left),changed);
  assert.equal(await transform(page.locator("#right")),changed);
  await divider.press("ArrowLeft");
  assert.equal(await divider.getAttribute("aria-valuenow"),"48");
  const b = await frame.boundingBox();
  await page.mouse.move(b.x+b.width*.48,b.y+b.height/2);
  await page.mouse.down();
  await page.mouse.move(b.x+b.width*.75,b.y+b.height/2,{steps:4});
  await page.mouse.up();
  assert.equal(await divider.getAttribute("aria-valuenow"),"75");
  await page.locator("#gray").click();
  assert.equal(await left.evaluate(img=>getComputedStyle(img).filter),"grayscale(1)");
  await page.keyboard.press("0");
  assert.equal(await transform(left),full);
  for(const width of [1024,768,390,320]) {
    await page.setViewportSize({width,height:844});
    await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    const [w,b] = await Promise.all([frame.boundingBox(),page.locator("#ruler").boundingBox()]);
    const text = await page.locator("#distance").textContent();
    assert(Math.abs(b.width/w.width*16-Number.parseFloat(text))<.01);
  }
  if (process.env.STUDY_SMALL) await page.screenshot({path:process.env.STUDY_SMALL,fullPage:true});
  await page.locator("#pair").click();
  assert(await divider.isHidden());
  assert.deepEqual(errors,[]);
  console.log("Passed local images, comparison, keyboard, shared zoom and pan, divider, grayscale and responsive scale.");
} finally {await browser.close()}
