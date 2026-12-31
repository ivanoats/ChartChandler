import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {test} from "node:test";
import {previewDocument, PreviewFormatError, previewReader} from "../../../apps/studio/app/preview/document.ts";

test("the 8 MiB preview budget counts actual bytes across all assets", async () => {
  const read = previewReader();
  const bytes = new Uint8Array(8 * 1024 * 1024 - 2);
  await read(new Response(bytes, {headers:{"Content-Length":"1"}}));
  assert.equal(await read(new Response("é")), "é");
  await assert.rejects(read(new Response("x")), PreviewFormatError);
  assert.equal(await previewReader()(new Response("x")), "x");
});

function moduleSource({body, policy}) {
  const scripts = [...body.matchAll(/<script type="module">([\s\S]*?)<\/script>/g)];
  assert.equal(scripts.length, 1);
  const source = scripts[0][1].replace(/\r\n?/g, "\n");
  const hash = createHash("sha256").update(source).digest("base64");
  assert(policy.split("; ").includes(`script-src 'sha256-${hash}'`));
  return source;
}

test("the built Vite package embeds its styles, module, worker and local data", async () => {
  const dist = "apps/map-export/dist/";
  const assets = [];
  const result = await previewDocument(await readFile(dist+"index.html", "utf8"), async name => {
    assets.push(name);
    if (name === "brief.json") return '{"title":"</ScRiPt><b>untrusted</b>"}';
    if (name === "data.geojson") return '{"type":"FeatureCollection","features":[]}';
    assert.match(name, /^assets\/[\w-]+\.(js|css)$/);
    return readFile(dist+name, "utf8");
  });
  const source = moduleSource(result);
  assert.equal(assets.length, 5);
  assert(assets.some(name=>name.startsWith("assets/maplibre-gl-worker-")));
  assert(source.includes("untrusted") && source.includes("FeatureCollection"));
  assert(result.body.includes("<style>"));
  assert(!/<b>untrusted|<meta http-equiv="Content-Security-Policy"|<script[^>]* src=/i.test(result.body));
});

const script = "<script src='./assets/index-foo.js' crossorigin type='module'></script>";
const style = "<link href='./assets/index-foo.css' rel='stylesheet' crossorigin>";
const code = "const fetch = 1, previewFiles = 2; const worker = 'maplibre-gl-worker-example.js';";
const read = async name => ({"assets/index-foo.js":code, "assets/index-foo.css":"body{}"})[name] ?? "{}";

test("reordered, single-quoted tags and module-local names survive inlining", async () => {
  const input = moduleSource(await previewDocument(script+style, read));
  assert(input.includes(code));
  const check = spawnSync(process.execPath, ["--input-type=module", "--check"], {input, encoding:"utf8"});
  assert.equal(check.status, 0, check.stderr);
});

test("reject ambiguous previews and active markup in raw JS or CSS", async () => {
  for (const html of ["", "<script></script>", "<script>1</script><script>2</script>", script, style, script+style+script])
    await assert.rejects(previewDocument(html, read), PreviewFormatError);
  for (const [name, invalid] of [["assets/index-foo.js",code+"</ScRiPt>"], ["assets/index-foo.js",code+"<!--"],
    ["assets/index-foo.js","0"], ["assets/index-foo.css","</StYLe><script>0</script>"]])
    await assert.rejects(previewDocument(script+style, file=>file===name ? invalid : read(file)), PreviewFormatError);
});
