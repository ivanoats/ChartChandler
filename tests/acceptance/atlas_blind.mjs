// A6 · Fixed synthetic atlas editions. No renderer imports or network access.
// node tests/acceptance/atlas_blind.mjs runs/treatments-c18haikb
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {lstatSync, readFileSync} from "node:fs";
import {join, resolve} from "node:path";
import {chromium} from "playwright";

// Only these independently pinned final pages may supply JavaScript.
const editions = [
  ["copper-vale", "leaders", [
    ["Mill Gate", "Aspen Terrace", "Quarry Steps", "Copper Ford", "Rail Cut"],
    ["Rail Cut", "Pine Flats", "Gull Point", "North Bluff"]
  ], [
    "ba9f474a5c050086d1d47618e54ebcd964c0e21760cc873fd51aa496e6f0ebcc",
    "dde9837508708688c3c5fcc16527dfa8a86a81acbc7f9b38580993667a1012eb",
    "2b2b8534048e94433ba0cc10287931e6bb46e3a043464147612044ffe2f0722e"
  ]],
  ["juniper-wash", "alternates", [
    ["Willow Draw", "Sandstone Bend", "Split Rock", "Fox Spring"],
    ["Raven Ridge", "Rim Spur", "Sage Hollow"],
    ["Dry Gulch", "Mule Creek", "Mesa View", "Juniper Pass"]
  ], [
    "c4a778f1727e10c7bb7921ada59a804fc655bc2b2b869272e750a1e502cc96f4",
    "27a7fb59ec77ae50d597566179f41adaddbba4e3322b5bc255848b1a6d0e94c8",
    "85e8d481d05117d8b6f465b1c8eefa4a191279c74e21fb029e33fd6d31f3ae18"
  ]]
];
// ADR-023 adds a single trailing Apache license comment after </html>.
// Independently verified against each original above. Require one complete
// edition for all six pages, even when the visible maps are identical.
const licensedPins = [
  "bd3187a3ad003ba1248ee045a749a7b8070d26e0a1b70834b0915383c784d0a8",
  "fe8f383d8a79aeffc0ed5a990c50a5b7baa25d1bc2581c1a1ed84d608b5773f0",
  "c226252a4aac072811be855b8956f793e4794f95c50e64883ffea7a6a3a4dc01",
  "351616a6c77f78028338ce91c0c9863919037224120b13463ef6eb01ae11fe46",
  "efe3463499095d016cac907a57da1e5bbd11240d65e14f4a77a9fb3ad33db8b2",
  "dd3018dd0b84feb5ef38decc5a07474445ee8f361b16163d6f1937207f3bd80f"
];
const colors = [
  {profile:"atlas-survey-v1", trail:"B5361D", ink:"183C35", water:"A6D8E0"},
  {profile:"atlas-ink-v1", trail:"111111", ink:"151515", water:"CCCCCC"},
  {profile:"atlas-heath-v1", trail:"61245F", ink:"302337", water:"9DCED0"}
];
const sha = bytes=>createHash("sha256").update(bytes).digest("hex");
const seed = 731;
const widths = [390, 1280];
const variants = {clean:null, decoration:null, "overpainted-trail":"trail", "covered-stop":"stop",
  "hidden-name":"label", "wrong-key":"legend", "false-scale":"scale"};

function trials(root) {
  const jobs = [];
  let folder = 0;
  let licensed;
  for (const [source, final, pages, pins] of editions) {
    for (const [i, palette] of colors.entries()) {
      let path = root;
      for (const component of [String(folder), final, "index.html"]) {
        path = join(path, component);
        assert(!lstatSync(path).isSymbolicLink(), "Linked input");
      }
      const stat = lstatSync(path);
      assert(stat.isFile() && stat.nlink===1 && stat.size<1_000_000, "Invalid input");
      const html = readFileSync(path);
      const sha256 = sha(html);
      if (folder===0) licensed = sha256===licensedPins[0];
      assert.equal(sha256, licensed ? licensedPins[folder] : pins[i], "Unrecognized atlas edition");
      folder++;
      for (const [index, names] of pages.entries()) {
        for (const width of widths) {
          for (const [variant, expected] of Object.entries(variants)) {
            jobs.push({source, width, sheet:index+1, html, names, palette, variant, expected, sha256});
          }
        }
      }
    }
  }
  let state = seed;
  for (let i=jobs.length-1; i>0; i--) {
    state = (Math.imul(1664525, state)+1013904223) >>> 0;
    const j = Math.floor((i+1)*state/2**32);
    [jobs[i],jobs[j]] = [jobs[j],jobs[i]];
  }
  return jobs;
}

// Change the composed display after the trusted HTML has rendered. In particular,
// trail and stop overlays leave the original vectors and their computed styles intact.
function alter(variant) {
  const $ = s=>document.querySelector(s);
  if (variant==="clean") return;
  if (variant==="decoration") return $("h1").style.borderBottom="1px dotted currentColor";
  if (variant==="false-scale") return $("#bar").style.transform="scaleX(.65)";
  if (variant==="wrong-key") return $("#legend i.water").style.backgroundColor="#8d153a";
  if (variant==="hidden-name") {
    document.querySelectorAll(".stop-label").item(document.querySelectorAll(".stop-label").length-1).style.opacity="0";
    return;
  }
  let x, y, radius;
  if (variant==="covered-stop") {
    const stop = $(".stop-symbol");
    x = stop.cx.baseVal.value;
    y = stop.cy.baseVal.value;
    radius = 5;
  } else if (variant==="overpainted-trail") {
    const route = $(".route");
    ({x,y} = route.getPointAtLength(route.getTotalLength()-19));
    radius = 8;
  } else throw Error("Unknown perturbation");
  const mask = document.createElementNS("http://www.w3.org/2000/svg","circle");
  for (const [k,v] of Object.entries({cx:x, cy:y, r:radius, fill:"var(--paper)"})) mask.setAttribute(k,v);
  $("#layer").append(mask);
}

// Probe receives only the rendered sheet and independent geographic/style controls.
function measure() {
  const $ = s=>document.querySelector(s);
  const box = node=>{
    const {x,y,width:w,height:h}=node.getBoundingClientRect();
    return {x:x+scrollX,y:y+scrollY,w,h};
  };
  const route = $("#map .route");
  const frame = box($("#map"));
  const stops = Array.from(document.querySelectorAll("#map .stop-symbol"),node=>box(node));
  const labels = Array.from(document.querySelectorAll("#map .stop-label"),n=>({name:n.textContent,...box(n)}));
  const ctm = route.getScreenCTM();
  const samples = [];
  for (let i=6; i<Math.floor(route.getTotalLength())-6; i++) {
    const p = route.getPointAtLength(i).matrixTransform(ctm);
    const x=p.x+scrollX, y=p.y+scrollY;
    const halo = stops.some(b=>Math.hypot(x-b.x-b.w/2,y-b.y-b.h/2)<=6*frame.w/342);
    samples.push(halo ? null : [x,y]);
  }
  return {samples, labels, stops, frame, bar:box($("#bar")), distance:$("#bar-label").innerText,
          swatch:box($("#legend i.water")), water:$("#legend i.water").parentElement.innerText.trim()};
}

// Decode a genuine full-page Chromium screenshot on a separate blank page. A
// cloned SVG or visibility flag alone misses ink obscured by a later mark.
async function pixels({png, scale, marks, names, palette}) {
  const image = new Image();
  image.src = "data:image/png;base64,"+png;
  await image.decode();
  const canvas = document.createElement("canvas");
  canvas.width=image.width;
  canvas.height=image.height;
  const ctx=canvas.getContext("2d");
  ctx.drawImage(image,0,0);
  const rgba=ctx.getImageData(0,0,image.width,image.height).data;
  const rgb = key=>palette[key].match(/../g).map(v=>Number.parseInt(v,16));
  const ink=rgb("ink"), line=rgb("trail"), water=rgb("water");
  function near(x,y,color) {
    x=Math.floor(x*scale);
    y=Math.floor(y*scale);
    if(x<0 || y<0 || x>=image.width || y>=image.height) return false;
    const k=4*(x+y*image.width);
    return Math.hypot(rgba[k]-color[0],rgba[k+1]-color[1],rgba[k+2]-color[2])<4;
  }
  const center=(b,c)=>near(b.x+b.w/2,b.y+b.h/2,c);
  function legible(b) {
    let count=0;
    for(let x=b.x; x<b.x+b.w; x+=1/scale)
      for(let y=b.y; y<b.y+b.h; y+=1/scale)
        if(near(x,y,ink) && ++count>5) return true;
    return false;
  }
  const findings=[];
  const fault=(element,observation)=>findings.push({element,observation});
  const {samples, labels, stops, frame, bar, distance, swatch}=marks;
  let n=0, visible=0, gap=0, longest=0;
  for(const p of samples) {
    if(!p) {gap=0;continue;}
    n++;
    if(near(p[0],p[1],line)) {visible++;gap=0;}
    else longest=Math.max(longest,++gap);
  }
  if(!n || visible/n<.95 || longest>=6) fault("trail",visible+"/"+n+" visible, longest gap "+longest);
  for(const name of names) {
    const box=labels.find(l=>l.name===name);
    if(!box || !legible(box)) fault("label","Unreadable "+name);
  }
  if(stops.length!==names.length || !stops.every(b=>center(b,ink))) fault("stop","Missing or covered stop center");
  if(marks.water!=="Water" || !center(swatch,water)) fault("legend","Incorrect water key");
  const claimed=/^(\d+) m$/.exec(distance);
  const measured=bar.w/(frame.w/342)*(.0254*20000/72);
  if(!claimed || Math.abs(measured-Number(claimed[1]))>1 || !near(bar.x+bar.w/2,bar.y+bar.h-1,ink))
    fault("scale",measured.toFixed(1)+" m measured, "+distance+" labelled");
  return {findings, samples:n, visible, longest};
}

async function inspect(page, decoder, names, palette) {
  const marks=await page.evaluate(measure);
  const png=await page.screenshot({fullPage:true,animations:"disabled",scale:"device"});
  const evidence=await decoder.evaluate(pixels,{marks,names,palette,png:png.toString("base64"),
                                              scale:await page.evaluate(()=>devicePixelRatio)});
  return {...evidence, pixels_sha256:sha(png)};
}

async function run(browser, queue, results) {
  const page=await browser.newPage({serviceWorkers:"block", reducedMotion:"reduce", deviceScaleFactor:2});
  const decoder=await browser.newPage({serviceWorkers:"block"});
  page.setDefaultTimeout(4000);
  const errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  page.on("console",m=>{if(m.type()==="error") errors.push(m.text());});
  let origin, body;
  await page.context().routeWebSocket("**/*",socket=>{errors.push("WebSocket"); return socket.close();});
  await page.context().route("**/*",route=>{
    if(route.request().url()===origin && route.request().isNavigationRequest())
      return route.fulfill({contentType:"text/html",body});
    errors.push("Unexpected request");
    return route.abort();
  });
  while(queue.length) {
    const [id,trial]=queue.shift();
    const {sheet,source,width,variant,expected,palette,html,names,sha256}=trial;
    const row={id,source,profile:palette.profile,sheet,width,sha256,variant,expected};
    try {
      origin="http://127.0.0.1/index.html?sheet="+sheet;
      body=html;
      errors.length=0;
      await page.setViewportSize({width,height:900});
      await page.goto(origin);
      await page.evaluate(()=>document.fonts.ready);
      assert.equal((await page.locator("#sheet").innerText()).split(" / ")[0],String(sheet));
      await page.evaluate(alter,variant);
      const result=await inspect(page,decoder,names,palette);
      assert(!errors.length,errors.join(", "));
      const detected=result.findings.length>0;
      const outcome=expected ? detected?"detected":"false_accept" : detected?"false_reject":"clean";
      results[id]={...row,...result,outcome,localized:expected ? result.findings.some(f=>f.element===expected) : null};
    } catch(error) {
      results[id]={...row,outcome:"abstained",error:error.message.split("\n")[0].slice(0,180)};
    }
  }
  await page.close();
  await decoder.close();
}

async function main() {
  const jobs=trials(resolve(process.argv[2]));
  const cases=[], queue=Array.from(jobs.entries());
  const browser=await chromium.launch({executablePath:process.env.CHART_CHROMIUM,
    args:["--disable-background-networking"]});
  try {
    await Promise.all([run(browser,queue,cases),run(browser,queue,cases)]);
  } finally {
    await browser.close();
  }
  const count=outcome=>cases.filter(r=>r.outcome===outcome).length;
  const faults=jobs.filter(j=>j.expected).length;
  const localized=cases.filter(r=>r.localized).length;
  const pass=localized===faults && count("clean")===jobs.length-faults && cases.length===jobs.length;
  return {accepted:false,verdict:pass?"pass":"fail",seed,widths,chromium:browser.version(),total:cases.length,
    faults,controls:count("clean"),detected:count("detected"),localized,false_accepts:count("false_accept"),
    false_rejects:count("false_reject"),abstentions:count("abstained"),diagnosis:"unverified",repair:"unverified",
    limits:"Frozen web edition at fit. Repeated views are correlated. No reader study or authorization.",cases};
}

try {
  const result=await main();
  console.log(JSON.stringify(result));
  if(result.verdict!=="pass") process.exitCode=1;
} catch(error) {
  console.log(JSON.stringify({accepted:false,verdict:"unverified",error:error.message.split("\n")[0].slice(0,180)}));
  process.exitCode=2;
}
