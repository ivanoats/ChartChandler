// A6. Inspect the delivered page only. Never load the producer's layout manifest.
import {chromium} from "playwright";
import {readFileSync} from "node:fs";
import assert from "node:assert/strict";

const html=readFileSync(process.argv[2]);
const count=Number(process.argv[3]);
const frameWidth=Number(process.argv[4]||342);
assert([342,540].includes(frameWidth));
const origin="http://127.0.0.1/index.html";
const errors=[];
const browser=await chromium.launch({executablePath:process.env.CHART_CHROMIUM,timeout:8000,
  args:["--disable-background-networking"]});
const result={sheets:[],bars:[],chromium:browser.version()};
try {
  const page=await browser.newPage({serviceWorkers:"block", reducedMotion:"reduce"});
  page.setDefaultTimeout(2000);
  page.on("pageerror",e=>errors.push(e.message));
  page.on("console",m=>{ if(m.type()==="error") errors.push(m.text()) });
  await page.context().routeWebSocket("**/*",socket=>{ errors.push("WebSocket"); return socket.close() });
  await page.context().route("**/*",route=>{
    if(route.request().url()===origin && route.request().isNavigationRequest()){
      return route.fulfill({contentType:"text/html",body:html});
    }
    errors.push("Unexpected request");
    return route.abort();
  });
  const $=s=>page.locator(s);
  for(const width of [1280,390]){
    await page.setViewportSize({width,height:900});
    await page.goto(origin);
    await page.evaluate(()=>document.fonts.ready);
    result.title=await $("h1").innerText();
    assert.match(await $("footer").innerText(),/synthetic test data/i,"Missing credit");
    assert(await $("#legend").isVisible(),"Missing legend");
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),"Horizontal overflow");
    for(let i=0;i<count;++i){
      if(i)await $("#next").press("Enter");
      await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
      assert.equal(await $("#sheet").innerText(),(i+1)+" / "+count);
      const sheet=await $("#map").evaluate((map,frameWidth)=>{
        const r=map.getBoundingClientRect();
        const nodes=s=>Array.from(map.querySelectorAll(s));
        const kinds=["route","road","contour","stream","woodland","water"];
        function color(n){
          const cs=getComputedStyle(n);
          return n.localName==="polyline"?cs.stroke:cs.fill;
        }
        function visible(n){
          const cs=getComputedStyle(n);
          const stroke=n.localName==="polyline";
          return n.checkVisibility({opacityProperty:true,visibilityProperty:true}) &&
            (stroke ? Number(cs.strokeOpacity)>0 && Number.parseFloat(cs.strokeWidth)>0 : Number(cs.fillOpacity)>0) &&
            color(n)!=="none" && color(n)!=="rgba(0, 0, 0, 0)";
        }
        // Reconstruct page units from browser pixels, independent of the SVG viewBox.
        const scale=frameWidth/r.width;
        const pos=(x,y)=>[(x-r.left)*scale,(y-r.top)*scale];
        function points(n){
          return Array.from(n.points,p=>{
            const q=p.matrixTransform(n.getScreenCTM());
            return pos(q.x,q.y);
          });
        }
        const marks=s=>nodes(s).filter(visible).map(n=>{
          const b=n.getBoundingClientRect();
          const m=n.getScreenCTM();
          const size=Number.parseFloat(getComputedStyle(n).fontSize)*Math.hypot(m.c,m.d)*scale;
          return {id:n.dataset.id,name:n.textContent,size,color:color(n),
            box:[...pos(b.left,b.top),...pos(b.right,b.bottom)]};
        });
        const leaders=[],symbols=marks(".stop-symbol");
        for(const line of nodes("polyline")){
          const cs=getComputedStyle(line);
          const backing=line.previousElementSibling;
          const paired=backing?.localName==="polyline"&&
            Math.abs(Number.parseFloat(getComputedStyle(backing).strokeWidth)-2.25)<.01;
          const path=points(line);
          const anchored=path.length===2&&symbols.some(({box:[x,y,u,v],color})=>
            cs.stroke===color&&path.some(([px,py])=>Math.hypot(px-(x+u)/2,py-(y+v)/2)<=.1));
          if(!paired&&!anchored&&Math.abs(Number.parseFloat(cs.strokeWidth)-.75)>=.01)continue;
          const stroke=(n,role,width)=>{
            if(n?.localName!=="polyline"||!visible(n))return false;
            const style=getComputedStyle(n);
            const rgb=style.getPropertyValue("--"+role).trim().slice(1).match(/../g)
              .map(c=>Number.parseInt(c,16)).join(", ");
            return style.stroke==="rgb("+rgb+")"&&+style.strokeOpacity===1&&+style.opacity===1&&
              style.strokeDasharray==="none"&&Math.abs(Number.parseFloat(style.strokeWidth)-width)<.01;
          };
          if(!stroke(line,"ink",.75)||!stroke(backing,"paper",2.25)||path.length!==2||
             JSON.stringify(points(backing))!==JSON.stringify(path))throw Error("Invalid label leader");
          leaders.push(path);
        }
        const {a,b,c,d}=map.getScreenCTM();
        return {frame:[0,0,frameWidth,r.height*scale],leaders,
          viewportLinear:[a,b,c,d].map(value=>value*scale),
          labels:marks(".stop-label"), symbols,
          hatches:nodes(".woodland-hatch").filter(visible).map(points),
          hatchInk:nodes(".woodland-hatch").filter(visible).map(n=>
            [color(n),Number.parseFloat(getComputedStyle(n).strokeWidth)]),
          hatched_key:getComputedStyle(document.querySelector("#legend i.woodland")).backgroundImage
            .includes("repeating-linear-gradient"),
          colors:Object.fromEntries(kinds.map(kind=>[kind,nodes("."+kind).filter(visible).map(color)])),
          layers:Object.fromEntries(kinds.map(kind=>
            [kind,nodes("."+kind).filter(visible).map(points)])),
          buttons:Array.from(document.querySelectorAll("[data-stop]"),n=>n.innerText)};
      },frameWidth);
      result.sheets.push({...sheet,width,page:i+1});
      const buttons=$("button[data-stop]");
      for(let j=0;j<await buttons.count();++j){
        const button=buttons.nth(j);
        await button.press("Enter");
        assert.equal(await button.getAttribute("aria-pressed"),"true");
        assert.equal(await $("#map .stop-symbol.active").getAttribute("data-id"),
                     await button.getAttribute("data-stop"));
      }
      await $("#reset").press("Enter");
    }
    const map=$("#map");
    const measure=async()=>page.evaluate(()=>{
      const transform=document.querySelector("#layer").getScreenCTM();
      const bar=document.querySelector("#bar").getBoundingClientRect();
      const label=document.querySelector("#bar-label").innerText;
      return {x:transform.e,unit:transform.a,length:bar.width,label};
    });
    const before=await measure();
    await map.press("+");
    const zoomed=await measure();
    assert(zoomed.unit>before.unit,"No keyboard zoom");
    await map.press("ArrowRight");
    assert.notEqual((await measure()).x,zoomed.x,"No keyboard pan");
    await map.press("0");
    assert(Math.abs((await measure()).unit-before.unit)<.001,"No keyboard reset");
    result.bars.push(before,zoomed);
    if(count>1)await $("#prev").press("Enter");
  }
  assert.deepEqual(errors,[]);
}catch(error){
  result.error=error.message.split("\n")[0].slice(0,200)||"Browser inspection failed";
}finally{
  await browser.close();
}
console.log(JSON.stringify(result));
