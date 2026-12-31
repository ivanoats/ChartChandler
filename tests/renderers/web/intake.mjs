// Exercise a built Studio with a temporary empty loopback registry.
import {chromium} from "playwright";
import {readFile, mkdtemp} from "node:fs/promises";
import {pathToFileURL} from "node:url";
import assert from "node:assert/strict";
import Ajv from "ajv/dist/2020.js";

const base = process.env.CHART_STUDIO_TEST_URL ?? "http://127.0.0.1:3219";
const output = await mkdtemp("runs/intake-screen-");
const json = async path => JSON.parse(await readFile(path,"utf8"));
const ajv = new Ajv({strict:true});
const proposed = ajv.compile(await json("spec/intake/proposal.schema.json"));
const {sources} = await json("spec/atlas-catalog.json");
const standardSources = Object.keys(sources).filter(key=>sources[key].group==="standard");
const schema = await json("spec/intake/requirements.schema.json");
schema.properties.geography.oneOf[0].properties.source.enum = Object.keys(sources);
const requirements = ajv.compile(schema);
const browser = await chromium.launch({executablePath:process.env.CHART_CHROMIUM});
console.log(output);
try {
  const context = await browser.newContext({viewport:{width:1260,height:960}});
  const page = await context.newPage();
  page.setDefaultTimeout(6000);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await context.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.origin === base || url.protocol === "file:") return route.continue();
    errors.push(url.origin);
    return route.abort();
  });
  const post = (origin, data) => context.request.post(base+"/plan/propose", {headers:{origin},data});
  assert.equal((await post("https://example.invalid",{})).status(),403);
  assert.equal((await post(base,{purpose:"a".repeat(65536)})).status(),413);
  assert.equal((await post(base,{})).status(),200);
  await page.goto(base);
  await page.getByRole("link",{name:/Plan a map/}).click();
  await page.waitForLoadState("networkidle");
  const control = name => page.locator('[name="'+name+'"]');
  const form = page.locator("form");
  const review = page.getByRole("region",{name:"Design review"});
  const fit = async name => {
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await page.screenshot({path:output+"/"+name+".png",fullPage:true});
  };
  const submit = async status => {
    const response = page.waitForResponse(r=>r.url()===base+"/plan/propose");
    await form.getByRole("button",{name:"Propose design"}).click();
    const reply = await response;
    assert.equal(reply.status(),200);
    const result = await reply.json();
    assert.ok(proposed(result),JSON.stringify(proposed.errors));
    assert.equal(result.status,status);
    await review.getByRole("button",{name:/Download proposal/}).waitFor();
    assert.ok(await review.evaluate(el=>document.activeElement===el));
    return result;
  };
  assert.deepEqual(await control("source").locator("option").evaluateAll(opts=>opts.map(o=>o.value)),
    ["", ...standardSources]);
  const example = await json("examples/intake/workshop.json");
  for (const key of ["purpose","audience","page_budget"]) await control(key).fill(String(example[key]));
  await control("source").selectOption(example.geography.source);
  await submit("needs_input");
  for(const need of example.needs) await page.locator('input[value="'+need+'"]').check();
  const result = await submit("proposed");
  assert.equal(result.design.scale,30000);
  assert.ok(!Object.hasOwn(result.answers,"stream_clearance"));
  assert.ok(!Object.hasOwn(result.answers,"road_clearance"));
  assert.equal(result.design.medium,"both");
  assert.equal(await review.locator("rect").count(),2);
  assert.equal(await review.locator("polyline").evaluate(el=>el.points.length),result.design.target_path.length);
  await fit("workshop");
  for (const name of ["answers","proposal"]) {
    const download = page.waitForEvent("download");
    await page.getByRole("button",{name:"Download "+name+" JSON"}).click();
    const file = await download;
    const value = await json(await file.path());
    assert.deepEqual(value,name==="answers"?result.answers:result);
    if (name==="answers") assert.ok(requirements(value));
  }
  await review.getByRole("button",{name:"Prepare MapSpecs"}).click();
  for (const medium of ["print","web"]) {
    const download = page.waitForEvent("download");
    await review.getByRole("button",{name:"Download "+medium+" MapSpec"}).click();
    const file = await download;
    const spec = await json(await file.path());
    assert.equal(spec.status,"draft");
    assert.equal(spec.medium,medium);
    assert.equal(spec.id,"planned-"+result.answers_sha256+"-"+medium);
    assert.equal(spec.version,"0.2");
    assert.deepEqual(spec.reviewed_proposal.answers,result.answers);
    assert.ok(spec.restrictions.every(text=>!text.startsWith("{")));
    await file.saveAs(output+"/"+medium+".mapspec.json");
  }
  await fit("drafts");
  await control("page_budget").fill("1");
  assert.equal(await review.locator("button").count(),0);
  await form.locator("summary").click();
  await control("max_denominator").fill("20000");
  const blocked = await submit("blocked");
  assert.equal(blocked.questions.length,2);
  await fit("blocked");
  await page.setViewportSize({width:320,height:740});
  assert.deepEqual(await control("source").locator("option").evaluateAll(options =>
    options.map(o => o.value).filter(Boolean)), standardSources);
  await control("source").selectOption("copper-vale");
  await control("max_denominator").fill("");
  await control("page_budget").fill("3");
  const second = await submit("proposed");
  assert.equal(second.answers.geography.source,"copper-vale");
  assert.ok(second.design.source_sha256);
  await review.getByRole("button",{name:"Prepare MapSpecs"}).click();
  await review.getByRole("button",{name:"Download web MapSpec"}).waitFor();
  await fit("copper-vale");
  const streams = form.getByRole("checkbox",{name:/Keep labels clear of streams/});
  const roads = form.getByRole("checkbox",{name:/Also keep labels clear of roads/});
  assert.equal(await roads.count(),0);
  await streams.check();
  assert.ok(!await roads.isChecked());
  const incompatible = await submit("needs_input");
  assert.ok(incompatible.questions.some(q=>q.includes("Stream clearance")));
  await page.locator('input[value="interactive"]').uncheck();
  await control("medium").selectOption("print");
  for (const [slug, protectRoads] of [["alder-fork",false],["basalt-brook",false],["basalt-brook",true]]) {
    await control("source").selectOption(slug);
    await roads.setChecked(protectRoads);
    const proposal = await submit("proposed");
    assert.equal(proposal.answers.geography.source, slug);
    assert.equal(proposal.design.source_sha256, sources[slug].sha256);
    assert.equal(proposal.answers.stream_clearance,true);
    if (protectRoads) {
      assert.equal(proposal.answers.road_clearance,true);
      await review.getByText(/Keep label backgrounds clear of roads/).waitFor();
    } else {
      assert.ok(!Object.hasOwn(proposal.answers,"road_clearance"));
    }
    await review.getByText(/Keep label backgrounds clear of streams/).waitFor();
    await review.getByRole("button",{name:"Prepare MapSpecs"}).click();
    const download = page.waitForEvent("download");
    await review.getByRole("button",{name:"Download print MapSpec"}).click();
    const spec = await json(await (await download).path());
    assert.equal(spec.medium,"print");
    assert.deepEqual(spec.reviewed_proposal.answers,proposal.answers);
    await fit(protectRoads ? slug+"-roads" : slug);
  }
  await page.getByRole("button",{name:"Start from a brief"}).click();
  await page.getByRole("button",{name:"Return to manual entry"}).click();
  assert.ok(await streams.isChecked() && await roads.isChecked());
  await streams.uncheck();
  assert.equal(await roads.count(),0);
  const ordinary = await submit("proposed");
  assert.ok(!Object.hasOwn(ordinary.answers,"stream_clearance"));
  assert.ok(!Object.hasOwn(ordinary.answers,"road_clearance"));
  await streams.check();
  assert.ok(!await roads.isChecked());
  assert.equal(await review.locator("button").count(),0);
  if (process.argv[2]) {
    for (const width of [320,1260]) {
      await page.setViewportSize({width,height:900});
      for(const name of ["workshop","conflict","district"]) {
        await page.goto(pathToFileURL(process.argv[2]+"/"+name+".html").href);
        await fit(name+"-"+width);
      }
    }
  }
  assert.deepEqual(errors,[]);
  console.log("Passed Studio intake, revisions, constraints, downloads, local origin and responsive checks");
} finally {
  await browser.close();
}
