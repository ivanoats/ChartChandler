// Run against a production Studio with an isolated loopback registry.
import assert from "node:assert/strict";
import {chromium} from "playwright";

const base = process.env.CHART_STUDIO_TEST_URL ?? "http://127.0.0.1:3219";
const browser = await chromium.launch({executablePath:process.env.CHART_CHROMIUM});
try {
  const page = await browser.newPage({viewport:{width:390,height:844}});
  page.setDefaultTimeout(7000);
  const errors = [];
  const proposals = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("request", request => {
    if (request.url() === base+"/plan/propose") proposals.push(request.postDataJSON());
  });
  await page.route("**/*", route =>
    new URL(route.request().url()).origin === base ? route.continue() : route.abort());
  const forbidden = await page.request.post(base+"/plan/brief",
    {headers:{origin:"https://example.invalid"}, data:{brief:"test"}});
  assert.equal(forbidden.status(),403);
  await page.goto(base+"/plan");
  await page.waitForLoadState("networkidle");
  const button = name => page.getByRole("button",{name,exact:true});
  const control = name => page.locator('[name="'+name+'"]');
  const submit = async name => {
    const response = page.waitForResponse(base+"/plan/propose");
    await button(name).click();
    const result = await (await response).json();
    assert.equal(result.status,"proposed");
    await button("Prepare MapSpecs").waitFor();
    return result;
  };
  await control("audience").fill("manual draft");
  await button("Start from a brief").click();
  const brief = page.getByLabel("Map brief");
  await brief.fill("Help families find gold in Atlantis. Two pages. Three pages.");
  await button("Draft requirements").click();
  await page.getByText("Unsupported or conflicting phrases").waitFor();
  assert.match(await page.getByRole("region",{name:"Brief reader"}).innerText(),/“Help families find gold in Atlantis”/);
  assert.equal(await control("source").inputValue(),"");
  assert.equal(await control("page_budget").inputValue(),"");
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await button("Edit brief and clear draft").click();
  await button("Use example").click();
  await button("Draft requirements").click();
  await page.getByText("“two printed pages”",{exact:true}).waitFor();
  assert.equal(await control("source").inputValue(),"copper-vale");
  assert.equal(await control("page_budget").inputValue(),"2");
  assert.equal(await control("audience").inputValue(),"walk leaders");
  await control("audience").fill("field leaders");
  await button("Confirm and propose design").click();
  assert.equal(await page.locator("form:invalid").count(),1);
  assert.deepEqual(proposals,[]);
  await page.getByRole("checkbox",{name:/I reviewed/}).check();
  await control("audience").fill("field leaders revisited");
  assert(!(await page.getByRole("checkbox",{name:/I reviewed/}).isChecked()));
  await control("audience").fill("field leaders");
  await page.getByRole("checkbox",{name:/I reviewed/}).check();
  await page.setViewportSize({width:1240,height:1000});
  const confirmed = await submit("Confirm and propose design");
  assert.equal(confirmed.answers.audience,"field leaders");
  await button("Return to manual entry").click();
  assert.equal(await button("Prepare MapSpecs").count(),0);
  assert.equal(await control("audience").inputValue(),"manual draft");
  await control("audience").fill("field leaders");
  await control("purpose").fill("trace the trail near streams in Copper Vale");
  await control("source").selectOption("copper-vale");
  await control("page_budget").fill("2");
  for (const value of ["water","paper","large_type"]) await page.locator('input[value="'+value+'"]').check();
  const manual = await submit("Propose design");
  assert.deepEqual(proposals,[manual.answers,manual.answers]);
  assert.equal(confirmed.answers_sha256,manual.answers_sha256);
  assert.deepEqual(confirmed,manual);
  assert.deepEqual(errors,[]);
  console.log("Studio brief, unsupported requests, explicit confirmation and typed parity passed",manual.answers_sha256);
} finally {
  await browser.close();
}
