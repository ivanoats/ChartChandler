// Test the production Next server and real ASGI registry against an isolated benchmark copy.
import {chromium} from "playwright";
import {createServer} from "node:net";
import {execFileSync, spawn} from "node:child_process";
import {once} from "node:events";
import {resolve} from "node:path";
import {cpSync, mkdtempSync, rmSync, existsSync, readFileSync} from "node:fs";
import {tmpdir} from "node:os";
import assert from "node:assert/strict";
import {setTimeout as sleep} from "node:timers/promises";
const root = mkdtempSync(tmpdir()+"/cc-studio-");
const children = [];
const python = "services/factory/.venv/bin/python";
const registry = {...process.env, CHART_CHANDLER_ROOT:root};
const loopback = "127.0.0.1";

async function freePort() {
  const server = createServer().listen(0,loopback);
  await once(server,"listening");
  const {port} = server.address();
  server.close();
  await once(server,"close");
  return String(port);
}

let browser;
async function start(bin,args,url,options={}) {
  const child = spawn(bin,args,{...options,stdio:"inherit"});
  children.push(child);
  for(let i=0;i<100;i++){
    if(child.exitCode!==null) break;
    await sleep(100);
    try { if ((await fetch(url)).ok) return; } catch {}
  }
  throw Error("Unable to start "+bin);
}
async function offline(page,host) {
  await page.goto(host);
  await page.getByRole("alert").filter({hasText:/local factory API/i}).waitFor();
  const response = await page.request.get(host+"/preview/"+"a".repeat(32)+"/index.html");
  assert.equal(response.status(),502);
  assert.match(response.headers()["content-type"],/^text\/plain/);
  assert.match(await response.text(),/local factory API/i);
  await page.getByRole("link",{name:/Plan a map/}).click();
  await page.waitForLoadState("networkidle");
  const brief = JSON.parse(readFileSync("examples/intake/workshop.json","utf8"));
  for (const key of ["purpose","audience","page_budget"])
    await page.locator('[name="'+key+'"]').fill(String(brief[key]));
  await page.locator('[name="source"]').selectOption(brief.geography.source);
  for (const need of brief.needs) await page.locator('input[value="'+need+'"]').check();
  await page.getByRole("button",{name:"Propose design"}).click();
  await page.getByRole("alert").filter({hasText:/local planner/i}).waitFor();
  await page.screenshot({path:"runs/studio-offline.png"});
}

async function isolated(page,selector) {
  const frame = page.locator(selector);
  assert.equal(await frame.getAttribute("sandbox"),"allow-scripts");
  assert.equal(await frame.contentFrame().locator("body").evaluate(()=>self.origin),"null");
  const response = await page.request.get(new URL(await frame.getAttribute("src"),page.url()).href);
  assert.equal(response.status(),200);
  const directives = response.headers()["content-security-policy"].split(";").map(line=>line.trim());
  for (const rule of ["default-src 'none'","frame-ancestors 'self'","base-uri 'none'","connect-src 'none'",
                      "form-action 'none'","sandbox allow-scripts"])
    assert(directives.includes(rule),"Missing preview policy: "+rule);
  assert.match(directives.find(rule=>rule.startsWith("script-src ")),/^script-src 'sha256-[A-Za-z0-9+/]{43}='$/);
}

async function liveFailure(page,host,job) {
  // Reuse only the synthetic benchmark's grant in our disposable copy. Fault the
  // actual worker after its first checkpoint, while the browser is subscribed.
  assert.match(job.id,/^[a-f0-9]{32}$/);
  const grant = JSON.parse(readFileSync(root+"/runs/"+job.id+"/approval.json","utf8"));
  assert(grant.reviewer==="TEST DOUBLE · synthetic benchmark only","Expected a synthetic benchmark");
  const enqueue = () => JSON.parse(execFileSync(python,
    ["-m","chart_chandler.cli","enqueue",grant.id],{env:registry})).id;
  const active = enqueue();
  const stream = host+"/events/"+active;
  const initial = page.waitForResponse(stream);
  await page.goto(host);
  const cursor = (await (await initial).text()).match(/^id: (\d+)/m)?.[1];
  assert(cursor,"Expected a queued event");
  await page.waitForURL(url=>url.searchParams.get("run")===active);
  const progress = page.getByRole("region",{name:"Run progress"});
  await progress.getByRole("status").filter({hasText:/queued/i}).waitFor();
  // Before we add another event, the first reconnect must replay no rows.
  const resumed = await page.waitForResponse(stream);
  const batch = await resumed.text();
  assert.match(batch,/^event: replay-end/m);
  assert.doesNotMatch(batch,/^id:/m);
  await progress.getByRole("status").filter({hasText:/No new events/i}).waitFor({timeout:15000});
  // Drop the end marker once. A partially received batch must neither appear
  // in the history nor advance the cursor beyond the real worker's events.
  await page.route(stream+"?after="+cursor,async route=>{
    const row={id:9999999,job:active,state:"RENDERING",detail:"incomplete batch"};
    await route.fulfill({contentType:"text/event-stream",body:`id: ${row.id}\ndata: ${JSON.stringify(row)}\n\n`});
  },{times:1});
  await progress.getByRole("status").filter({hasText:/retrying/i}).waitFor({timeout:15000});
  // A newer run must not steal the selection when the terminal event refreshes Studio.
  enqueue();
  execFileSync(python,["-c",`
from pathlib import Path
import sys
from unittest.mock import patch
from chart_chandler.workflow import Factory
with patch("chart_chandler.workflow.design", side_effect=RuntimeError("injected")):
    result = Factory(Path(sys.argv[1])).work(sys.argv[2])
    assert result["state"] == "FAILED"
`,root+"/runs",active],{env:registry});
  await progress.getByRole("status").filter({hasText:/RuntimeError/}).waitFor();
  await page.locator('aside a[aria-current="page"]').filter({hasText:/failed/i}).waitFor();
  assert.equal(await progress.getAttribute("data-state"),"FAILED");
  await progress.getByText("Run history").click();
  const history = await progress.innerText();
  assert.doesNotMatch(history,/incomplete batch|No new events|Retrying/i);
  assert.equal(history.match(/queued/gi)?.length,1);
  for (const stage of [/sourcing/i,/designing/i,/failed/i]) assert.match(history,stage);
  assert.equal(page.url(),host+"/?run="+active);
  await page.screenshot({path:"runs/studio-failed.png"});
}

try {
  const port = await freePort();
  const api = "http://"+loopback+":"+port;
  let studioPort = await freePort();
  while (studioPort===port) studioPort = await freePort();
  const host = "http://"+loopback+":"+studioPort;
  cpSync(resolve(process.argv[2]),root+"/runs",{recursive:true});
  await start(process.execPath,["node_modules/next/dist/bin/next","start","-H",loopback,"-p",studioPort],
    host,{cwd:"apps/studio",env:{...process.env,CHART_CHANDLER_API_URL:api,NEXT_TELEMETRY_DISABLED:"1"}});
  browser = await chromium.launch({executablePath:process.env.CHART_CHROMIUM});
  const page = await browser.newPage({viewport:{width:1360,height:1000}});
  page.setDefaultTimeout(10000);
  await page.route("**/*", r=>new URL(r.request().url()).origin===host?r.continue():r.abort());
  const errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  const atlas = existsSync(root+"/runs/pairs.json");
  if (!atlas) await offline(page,host);
  await start(python,["-m","uvicorn","chart_chandler.api:local_app",
    "--factory","--no-proxy-headers","--no-access-log","--host",loopback,"--port",port],api+"/health",{env:registry});
  const [job] = await (await fetch(api+"/v1/recent")).json();
  const events = api+"/v1/jobs/"+job.id+"/events";
  const batch = await (await fetch(events)).text();
  const ids = Array.from(batch.matchAll(/^id: (\d+)/gm), m => m[1]);
  assert(ids.length>=10);
  const replay = await (await fetch(events,{headers:{"Last-Event-ID":ids.at(-2)}})).text();
  assert.deepEqual(Array.from(replay.matchAll(/^id: (\d+)/gm), m => m[1]), ids.slice(-1));
  const proxy = host+"/events/"+job.id;
  const idle = await fetch(proxy+"?after="+ids.at(-3));
  assert.deepEqual(Array.from((await idle.text()).matchAll(/^id: (\d+)/gm), m => m[1]), ids.slice(-2));
  const resumed = await fetch(proxy+"?after="+ids.at(-3),{headers:{"Last-Event-ID":ids.at(-2)}});
  assert.match(resumed.headers.get("content-type"),/^text\/event-stream/);
  assert.deepEqual(Array.from((await resumed.text()).matchAll(/^id: (\d+)/gm), m => m[1]), ids.slice(-1));
  assert.equal((await fetch(proxy,{headers:{"Last-Event-ID":"-1"}})).status,400);
  assert.equal((await fetch(proxy+"?after=-1")).status,400);
  assert.equal((await fetch(host+"/events/invalid")).status,404);
  if (atlas) {
    const [pair] = JSON.parse(readFileSync(root+"/runs/pairs.json","utf8"));
    for(const medium of ["print","web"]){
      const id=pair.jobs[medium][1];
      await page.goto(host+"/?run="+id);
      await page.getByRole("heading",{name:"Cartographic repair"}).waitFor({timeout:5000});
      assert.match(await page.locator(".atlas").innerText(), /Owner review required/);
      assert.match(await page.locator(".decision").first().innerText(),/LBL-01/);
      for (const sheet of [1,2]){
        if(sheet===2)await page.getByRole("link",{name:"Sheet 2"}).click();
        await page.locator('.atlas nav a[aria-current="page"][aria-label="Sheet '+sheet+'"]').waitFor();
        if(medium==="print"){
          const images=page.locator(".proofs img");
          assert.equal(await images.count(),2);
          await images.evaluateAll(imgs=>Promise.all(imgs.map(i=>i.decode())));
          assert(await images.evaluateAll(imgs=>imgs.every(img=>img.naturalWidth===1875)));
          if(sheet===1)await page.locator(".atlas").screenshot({path:"runs/studio-repairs.png"});
        }else{
          for(const heading of ["Original","Current"]){
            const frame=page.frameLocator('iframe[title^="'+heading+'"]');
            await frame.locator("#sheet").filter({hasText:sheet+" /"}).waitFor({timeout:5000});
            await isolated(page,'iframe[title^="'+heading+'"]');
            await frame.locator("#stops button").first().click();
            assert.match(await frame.locator("#details").innerText(),/km from the start/);
          }
        }
      }
      if(await page.getByRole("link",{name:"Revision 1"}).count()){
        await page.getByRole("link",{name:"Revision 1"}).click();
        await page.getByText("Revision 1",{exact:true}).last().waitFor();
        await page.locator('.proofs figcaption strong').filter({hasText:"Revision 1"}).waitFor();
      }
      await page.setViewportSize({width:390,height:844});
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      await page.setViewportSize({width:1360,height:1000});
    }
    console.log("Studio original and corrected print and web sheets, owner gate, revision switch, layout and SSE replay passed.");
  } else {
    // Retry the same form after API startup. No reload or re-entry of answers.
    await page.getByRole("button",{name:"Propose design"}).click();
    await page.getByRole("heading",{name:/2 sheets .*1:30,000/}).waitFor();
    execFileSync(process.execPath,["tests/renderers/web/intake.mjs"],
      {env:{...process.env,CHART_STUDIO_TEST_URL:host},stdio:"inherit"});
    execFileSync(process.execPath,["tests/renderers/web/brief.mjs"],
      {env:{...process.env,CHART_STUDIO_TEST_URL:host},stdio:"inherit"});
    await page.goto(host);
    await page.getByRole("heading",{name:"Meridian Reach"}).waitFor({timeout:5000});
    await page.locator(".check").first().waitFor({timeout:5000});
    assert.equal(job.state,"BLOCKED");
    await page.locator('[data-state="BLOCKED"] [role="status"]').filter({hasText:/independent checks/i}).waitFor();
    const frame = page.frameLocator("iframe");
    await frame.locator("#map[data-ready=true]").waitFor({timeout:5000});
    const preview = page.frames().find(child=>child.url().startsWith(host+"/preview/"));
    await preview.waitForFunction(()=>{
      const ids = window.chartChandlerFeatures().map(pair=>pair.join("/"));
      return ["route/route","points/route-start","points/route-end"].every(id=>ids.includes(id));
    });
    assert.equal(await frame.locator("#error").innerText(),"");
    await isolated(page,"iframe");
    await page.screenshot({path:"runs/studio.png"});
    await page.setViewportSize({width:390,height:844});
    await frame.getByRole("button",{name:"Show entire route"}).click();
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
    assert(await frame.locator("body").evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
    await liveFailure(page,host,job);
    console.log("Studio offline retry, isolated preview, completed run, live failure and SSE replay passed");
  }
  assert.deepEqual(errors,[]);
} finally {
  await browser?.close();
  for(const child of children.reverse()) {
    if(child.exitCode===null && child.signalCode===null){
      const closed = once(child,"exit");
      child.kill("SIGTERM");
      await closed;
    }
  }
  rmSync(root,{recursive:true,force:true});
}
