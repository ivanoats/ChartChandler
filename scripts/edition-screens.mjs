// Capture both local editions at identical viewport dimensions and device scale.
import {chromium} from "playwright";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";
import assert from "node:assert/strict";
const browser=await chromium.launch({executablePath:process.env.CHART_CHROMIUM,args:["--disable-background-networking"]});
try{
  for(const [i,folder] of process.argv.slice(2).entries()){
    for(const [width,height,name] of [[1360,900,"wide"],[390,844,"mobile"],[320,740,"narrow"]]){
      const page=await browser.newPage({viewport:{width,height},deviceScaleFactor:1,serviceWorkers:"block"});
      const errors=[];
      page.on("pageerror",e=>errors.push(e.message));
      await page.route(/^https?:/,r=>{errors.push(r.request().url());return r.abort()});
      await page.goto(pathToFileURL(resolve(folder,"proof/web/index.html")).href);
      await page.evaluate(async()=>{await document.fonts.ready;await document.querySelector("#plate").decode()});
      if(i===1){
        const labels=page.locator(".stop-label");
        await labels.first().waitFor();
        const boxes=await labels.evaluateAll(nodes=>nodes.map(el=>{
          const {x,y,width,height}=el.getBoundingClientRect();
          return {name:el.textContent,x,y,width,height,size:Number.parseFloat(getComputedStyle(el).fontSize)};
        }));
        console.log(width,boxes.map(b=>[b.name,b.size]));
        assert.equal(boxes.length,4);
        for(const [n,b] of boxes.entries()){
          assert(b.size>=13 && b.x>=0 && b.x+b.width<=width);
          for(const c of boxes.slice(n+1)){
            assert(b.x>=c.x+c.width||b.x+b.width<=c.x||b.y>=c.y+c.height||b.y+b.height<=c.y);
          }
        }
      }
      await page.screenshot({path:join(folder,"view-"+name+".png")});
      if(name==="mobile")await page.locator(".chart").screenshot({path:join(folder,"profile-mobile.png")});
      assert.deepEqual(errors,[]);
      await page.close();
    }
  }
}finally{await browser.close()}
