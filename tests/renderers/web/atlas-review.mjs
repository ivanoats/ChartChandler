import {chromium} from "playwright";
import {existsSync} from "node:fs";
import assert from "node:assert/strict";
import {fileURLToPath,pathToFileURL} from "node:url";
import {resolve} from "node:path";

const browser=await chromium.launch({executablePath:process.env.CHART_CHROMIUM});
try {
  const p=await browser.newPage({viewport:{width:1240,height:810}});
  const errors=[];
  p.on("pageerror",e=>errors.push(e.message));
  await p.route(/^https?:/,r=>{errors.push(r.request().url());return r.abort()});
  await p.goto(pathToFileURL(resolve(process.argv[2])).href);
  const select=(key,index)=>p.selectOption("#"+key,{index});
  const count=key=>p.locator("#"+key+" option").count();
  async function inspect(){
    const sizes=await p.locator("img").evaluateAll(imgs=>Promise.all(imgs.map(async img=>{
      await img.decode();return [img.naturalWidth,img.naturalHeight];
    })));
    assert.equal(sizes.length,2);
    assert((await p.locator("figure p").allTextContents()).every(s=>s.startsWith("All sheets · ")));
    assert.deepEqual(sizes[0],sizes[1]);
    for(const url of await p.locator("a").evaluateAll(links=>links.map(a=>a.href))){
      assert(existsSync(fileURLToPath(url)),url);
    }
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  }
  await inspect();
  if(process.env.ATLAS_SCREEN)await p.screenshot({path:process.env.ATLAS_SCREEN+".png",fullPage:true});
  let pairs=0;
  for(let a=0;a<await count("place");a++){
    await select("place",a);
    for(let b=0;b<await count("style");b++){
      await select("style",b);
      for(let c=0;c<await count("sheet");c++){
        await select("sheet",c);
        for(let d=0;d<await count("attempt");d++){
          if(d)await select("attempt",d);
          for(const mode of ["sheetView","detail"]){
            await p.click("#"+mode);
            await inspect();
            pairs++;
          }
        }
      }
    }
  }
  for(const width of [390,320]){
    await p.setViewportSize({width,height:844});
    await p.click("summary");
    await inspect();
    if(process.env.ATLAS_SCREEN)await p.screenshot({path:process.env.ATLAS_SCREEN+"-"+width+".png",fullPage:true});
  }
  assert.deepEqual(errors,[]);
  console.log(pairs+" comparisons, image dimensions, links, 320–1240 px layout and offline loading passed");
}finally{await browser.close()}
