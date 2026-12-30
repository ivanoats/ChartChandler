// Test the production Next server and real ASGI registry against an isolated benchmark copy.
import {chromium} from "playwright";
import {spawn} from "node:child_process";
import {once} from "node:events";
import {resolve} from "node:path";
import {cpSync, mkdtempSync, rmSync, existsSync, readFileSync} from "node:fs";
import {tmpdir} from "node:os";
import assert from "node:assert/strict";
import {setTimeout as sleep} from "node:timers/promises";
const root = mkdtempSync(tmpdir()+"/cc-studio-");
const children = [];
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
try {
  const api = "http://127.0.0.1:8000";
  const host = "http://127.0.0.1:3000";
  cpSync(resolve(process.argv[2]),root+"/runs",{recursive:true});
  await start("services/factory/.venv/bin/python",["-m","uvicorn","chart_chandler.api:local_app",
    "--factory","--no-proxy-headers","--host","127.0.0.1","--port","8000"],api+"/health",
    {env:{...process.env,CHART_CHANDLER_ROOT:root}});
  await start(process.execPath,["node_modules/next/dist/bin/next","start","-H","127.0.0.1","-p","3000"],
    host,{cwd:"apps/studio",env:{...process.env,NEXT_TELEMETRY_DISABLED:"1"}});
  const [job] = await (await fetch(api+"/v1/recent")).json();
  const events = api+"/v1/jobs/"+job.id+"/events";
  const batch = await (await fetch(events)).text();
  const ids = Array.from(batch.matchAll(/^id: (\d+)/gm), m => m[1]);
  assert(ids.length>=10);
  const replay = await (await fetch(events,{headers:{"Last-Event-ID":ids.at(-2)}})).text();
  assert.deepEqual(Array.from(replay.matchAll(/^id: (\d+)/gm), m => m[1]), ids.slice(-1));
  browser = await chromium.launch({executablePath:process.env.CHART_CHROMIUM});
  const page = await browser.newPage({viewport:{width:1360,height:1000}});
  await page.route("**/*", r=>new URL(r.request().url()).origin===host?r.continue():r.abort());
  if (existsSync(root+"/runs/pairs.json")) {
    const [pair] = JSON.parse(readFileSync(root+"/runs/pairs.json","utf8"));
    const errors=[];
    page.on("pageerror", e => errors.push(e.message));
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
    assert.deepEqual(errors,[]);
    console.log("Studio original and corrected print and web sheets, owner gate, revision switch, layout and SSE replay passed.");
  } else {
    await page.goto(host);
    await page.getByRole("heading",{name:"Meridian Reach"}).waitFor({timeout:5000});
    await page.locator(".check").first().waitFor({timeout:5000});
    const frame = page.frameLocator("iframe");
    await frame.locator("#map[data-ready=true]").waitFor({timeout:5000});
    await page.screenshot({path:"runs/studio.png"});
    await page.setViewportSize({width:390,height:844});
    await frame.getByRole("button",{name:"Show entire route"}).click();
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
    assert(await frame.locator("body").evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
    console.log("Studio desktop and mobile preview, real SSE replay passed");
  }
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
