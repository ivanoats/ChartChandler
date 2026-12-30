import {chromium} from "playwright";
import assert from "node:assert/strict";
import {existsSync,readFileSync} from "node:fs";
import {resolve,join} from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";

const root=resolve(process.argv[2]);
const cases=JSON.parse(readFileSync(join(root,"comparison.json"))).cases;
assert.equal(cases.length,6);
const browser=await chromium.launch({executablePath:process.env.CHART_CHROMIUM});
let count=0;
try {
  const context=await browser.newContext({serviceWorkers:"block"});
  const errors=[];
  await context.route(/^https?:/,route=>{errors.push(route.request().url());return route.abort();});
  const page=await context.newPage(), detail=await context.newPage();
  for(const p of [page,detail]){
    p.on("pageerror",e=>errors.push(e.message));
    p.setDefaultTimeout(4000);
  }
  for(const width of [320,390,1360]){
    for(const p of [page,detail])await p.setViewportSize({width,height:900});
    await page.goto(pathToFileURL(join(root,"index.html")).href);
    await page.locator("img").evaluate(i=>i.decode());
    await page.screenshot({path:"runs/brief-view-"+width+".png"});
    for(const c of cases){
      await page.locator("nav button",{hasText:c.title}).click();
      await page.click('[data-task="'+c.task+'"]');
      assert.equal(await page.locator("#purpose").innerText(),c.purpose);
      assert.equal(await page.locator("#scale").innerText(),"1:"+c.scale.toLocaleString("en-US"));
      assert.equal(await page.locator("#records a").count(),24);
      const initial=c.key==="copper-vale-crossings"?1:0;
      assert.equal(await page.locator("#names").innerText(),c.pages[initial].join(" · "));
      if(initial)await page.locator("#prev").press("Enter");
      if(width===1360)await page.click("summary");
      for(let i=0;i<c.pages.length;i++){
        if(i)await page.locator("#next").press("Enter");
        await page.locator("img").evaluate(node=>node.decode());
        assert.equal(await page.locator("#names").innerText(),c.pages[i].join(" · "));
        assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        assert.equal(await page.locator("#next").isDisabled(),i+1===c.pages.length);
        for(const href of await page.locator("a").evaluateAll(nodes=>nodes.map(n=>n.href))){
          assert(existsSync(fileURLToPath(href)),href);
        }
        assert((await page.locator("#pdf").getAttribute("href")).endsWith("#page="+(i+1)));
        await detail.goto(await page.locator("#web").evaluate(a=>a.href));
        assert.equal(await detail.locator("#sheet").innerText(),(i+1)+" / "+c.pages.length);
        assert.deepEqual(await detail.locator("button[data-stop]").allTextContents(),c.pages[i]);
        assert(await detail.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        await detail.locator("button[data-stop]").first().press("Enter");
        assert.equal(await detail.locator("#layer").evaluate(n=>n.transform.baseVal.consolidate().matrix.a).then(k=>k.toFixed(1)),
                     width<740 && c.family==="overview"?"2.7":"2.0");
        count++;
      }
      if(width===1360)await page.click("summary");
    }
  }
  assert.equal(count,33);
  assert.deepEqual(errors,[]);
  console.log(count+" offline sheet views with verified links, selection, zoom and matching names");
} finally {await browser.close()}
