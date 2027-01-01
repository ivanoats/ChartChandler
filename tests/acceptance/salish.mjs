// Observe the delivered standalone viewer. Reject all other resource requests.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {chromium} from "playwright";

const html = readFileSync(process.argv[2]);
const url = "http://127.0.0.1/index.html";
const errors = [];
const browser = await chromium.launch({executablePath:process.env.CHART_CHROMIUM,
  args:["--disable-background-networking"], timeout:8000});

function measure(map) {
  const r = map.getBoundingClientRect();
  const scale = 720 / r.width;
  const visible = n => n.checkVisibility({opacityProperty:true, visibilityProperty:true});
  const all = selector => [...map.querySelectorAll(selector)].filter(visible);
  const paint = (n, fill) => {
    const css = getComputedStyle(n);
    return fill ? css.fill : css.stroke;
  };
  const project = (n,x,y) => {
    const p = new DOMPoint(x,y).matrixTransform(n.getScreenCTM());
    return [(p.x - r.left)*scale, (p.y - r.top)*scale];
  };
  const bounds = n => {
    const b = n.getBoundingClientRect();
    return [(b.left-r.left)*scale,(b.top-r.top)*scale,(b.right-r.left)*scale,(b.bottom-r.top)*scale];
  };
  const size = n => {
    const m = n.getScreenCTM();
    return Number.parseFloat(getComputedStyle(n).fontSize)*Math.hypot(m.c,m.d)*scale;
  };
  const points = n => Array.from(n.points,p=>project(n,p.x,p.y));
  const bar = all(".scale-bar")[0];
  return {
    height:r.height*scale,
    shafts:all("polyline.departure").filter(n=>paint(n,false)==="rgb(18, 89, 145)"
      && getComputedStyle(n).strokeWidth==="3px" && getComputedStyle(n).strokeDasharray==="none").map(points),
    heads:all("polygon.departure-tip").filter(n=>paint(n,true)==="rgb(18, 89, 145)").map(points),
    paths:all(".crossing").map(n=>{
      if (paint(n,false)!=="rgb(173, 59, 36)" || getComputedStyle(n).strokeDasharray!=="none")
        throw Error("Wrong crossing treatment");
      return points(n);
    }),
    dots:all(".terminal").filter(n=>paint(n,true)==="rgb(23, 63, 72)").map(bounds),
    labels:all(".terminal-label").map(n=>({name:n.textContent.trim(),box:bounds(n),size:size(n)})),
    bar:bar ? bounds(bar) : null,
  };
}

async function inspect(page,width) {
  await page.setViewportSize({width,height:900});
  await page.goto(url);
  await page.evaluate(()=>document.fonts.ready);
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth), "Horizontal overflow");
  const map = page.locator("#map");
  assert(await map.isVisible() && await map.evaluate(n=>n.tabIndex>=0 && n.getAttribute("aria-labelledby")), "No keyboard map");
  const initial = await map.evaluate(measure);
  const image = await map.screenshot({animations:"disabled"});
  const text = await page.locator("body").innerText();
  const annotation = page.getByText("Orcas to Friday Harbor · direct departure west (schematic)",{exact:true});
  const legend = await annotation.isVisible() && await annotation.evaluate(n=>n.checkVisibility({
    opacityProperty:true,visibilityProperty:true})) ? (await annotation.screenshot()).toString("base64") : null;
  const credits = [];
  const terms = page.locator(".credit p,.warning");
  assert.equal(await terms.count(),3);
  for (const el of await terms.all()) {
    assert(await el.evaluate(n=>n.checkVisibility({opacityProperty:true,visibilityProperty:true})
      && Number.parseFloat(getComputedStyle(n).fontSize)>=10),"Hidden or illegible credit or limitation");
    credits.push({text:await el.innerText(),image:(await el.screenshot()).toString("base64")});
  }
  const view = ()=>map.evaluate(n=>{
    const {x,y,width,height} = n.viewBox.baseVal;
    return [x,y,width,height];
  });
  const original = await view();
  assert.deepEqual(original,[0,0,720,432]);
  await map.press("+");
  const enlarged = await view();
  assert(enlarged[2]<720,"Missing keyboard zoom");
  await map.press("ArrowRight");
  assert.notEqual((await view())[0],enlarged[0],"Missing keyboard pan");
  await map.press("-");
  assert((await view())[2]>enlarged[2],"Missing keyboard zoom out");
  await map.press("+");
  await map.press("Home");
  assert.deepEqual(await view(),original);
  await page.locator("#zoom-in").press("Enter");
  const zoom = await view();
  assert(zoom[2]<720);
  await page.locator("#zoom-out").press("Enter");
  assert((await view())[2]>zoom[2]);
  const stops = page.locator("button[data-stop]");
  assert.equal(await stops.count(),4);
  const selections = {};
  for(let i=0;i<4;i++){
    const button = stops.nth(i);
    assert(await button.isVisible() && await button.evaluate(n=>n.tabIndex>=0));
    await button.press("Enter");
    selections[await button.getAttribute("data-stop")] = {
      label:await button.innerText(),detail:await page.locator("#detail").innerText(),view:await view()
    };
  }
  await page.locator("#reset").press("Enter");
  assert.deepEqual(await view(),original);
  return {...initial,text,legend,credits,selections,image:image.toString("base64")};
}

try {
  const page = await browser.newPage({deviceScaleFactor:2,serviceWorkers:"block",reducedMotion:"reduce"});
  page.setDefaultTimeout(3000);
  page.on("pageerror",e=>errors.push(e.message));
  page.on("console",m=>{if(m.type()==="error")errors.push(m.text());});
  await page.context().routeWebSocket("**/*",socket=>{errors.push("WebSocket"); return socket.close();});
  await page.context().route("**/*",route=>{
    if(route.request().url()===url && route.request().isNavigationRequest())
      return route.fulfill({contentType:"text/html",body:html});
    errors.push("Unexpected request");
    return route.abort();
  });
  const results = [];
  for(const width of [1280,390]) results.push(await inspect(page,width));
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify(results));
} finally {
  await browser.close();
}
