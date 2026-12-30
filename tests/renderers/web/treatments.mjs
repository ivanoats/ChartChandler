import assert from "node:assert/strict";
import {existsSync} from "node:fs";
import {fileURLToPath,pathToFileURL} from "node:url";
import {resolve} from "node:path";
import {chromium} from "playwright";

const browser=await chromium.launch({executablePath:process.env.CHART_CHROMIUM});
try{
  const p=await browser.newPage({viewport:{width:1380,height:870}});
  const errors=[];
  p.on("pageerror",e=>errors.push(e.message));
  await p.route(/^https?:/,req=>{errors.push(req.request().url());return req.abort()});
  await p.goto(pathToFileURL(resolve(process.argv[2])).href);
  async function inspect(){
    await p.locator("img").evaluateAll(imgs=>Promise.all(imgs.map(img=>img.decode())));
    for(const href of await p.locator("a").evaluateAll(links=>links.map(a=>a.href))){
      assert(existsSync(fileURLToPath(href)),href);
    }
    assert.equal(await p.locator("figure.chosen").count(),1);
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  }
  await inspect();
  if(process.env.VIEW_CAPTURE)await p.screenshot({path:process.env.VIEW_CAPTURE+".png",fullPage:true});
  let seen=0;
  for(const width of [1380,390,320]){
    await p.setViewportSize({width,height:860});
    for(const source of ["copper-vale","juniper-wash"]){
      await p.selectOption("#place",source);
      for(const task of ["crossings","woodland","reproduction"]){
        await p.selectOption("#task",task);
        const initial=await p.locator("#sheet").inputValue();
        const focused=(await p.locator("#purpose").innerText()).startsWith("Sheet ");
        if(focused)assert((await p.locator("#purpose").innerText()).startsWith("Sheet "+(+initial+1)+" task"));
        assert.equal(await p.locator("figure").count(),task==="reproduction"?1:3);
        for(let index=0;index<await p.locator("#sheet option").count();index++){
          await p.selectOption("#sheet",{index});
          assert.equal(await p.locator("#scale").innerText(),focused&&index!==+initial?
            "Reading task on sheet "+(+initial+1):"1:20,000 in print");
          for(const id of ["page","crop"]){
            await p.click("#"+id);
            await inspect();
            assert.equal(await p.locator("#"+id).getAttribute("aria-pressed"),"true");
            for(const href of await p.locator('figure a[href*="html"]').evaluateAll(as=>as.map(a=>a.href))){
              assert.equal(new URL(href).searchParams.get("sheet"),String(index+1));
            }
            seen++;
          }
        }
      }
    }
    await p.click("summary");
    await inspect();
    if(process.env.VIEW_CAPTURE&&width===390)await p.screenshot({path:process.env.VIEW_CAPTURE+"-390.png",fullPage:true});
  }
  assert.equal(seen,90);
  assert.deepEqual(errors,[]);
  console.log(seen+" offline views passed including all local links, image decoding, selections, and widths 320–1380");
}finally{await browser.close()}
