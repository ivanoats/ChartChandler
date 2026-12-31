import {createHash} from "node:crypto";

type ReadAsset = (name:string) => Promise<string>;

// A sandboxed document has an opaque origin. Package the checkpoint's actual
// Vite assets in memory instead of granting CORS access to local job data.
// A module-local fetch binding also works with already rendered maps. MapLibre
// builds its own data: worker in an opaque origin. No global APIs are changed.
async function mapDocument(html:string, read:ReadAsset) {
  const moduleTag = /<script type="module" crossorigin src="\.\/(assets\/[\w-]+\.js)"><\/script>/.exec(html);
  const styleTag = /<link rel="stylesheet" crossorigin href="\.\/(assets\/[\w-]+\.css)">/.exec(html);
  if (!moduleTag || !styleTag) throw new Error("Missing map assets");
  const [code, css, brief, data] = await Promise.all([
    read(moduleTag[1]), read(styleTag[1]), read("brief.json"), read("data.geojson")
  ]);
  const worker = code.match(/maplibre-gl-worker-[\w-]+\.js/)?.[0];
  if (!worker || /<\/script/i.test(code) || /<\/style/i.test(css)) throw new Error("Unsupported map bundle");
  const source = await read("assets/" + worker);
  const files = JSON.stringify({"brief.json":brief, "data.geojson":data, [worker]:source}).replaceAll("<", "\\u003c");
  const prelude = `
const previewFiles = ${files};
const fetch = async url => {
  const name = new URL(url, document.baseURI).pathname.split("/").pop();
  if (!Object.hasOwn(previewFiles, name)) throw Error("Unknown map resource");
  return new Response(previewFiles[name]);
};
`;
  // The static package's self-only policy applies to a normal HTTP origin.
  // The response header below replaces it for this self-contained preview.
  return html.replace(/<meta http-equiv="Content-Security-Policy"[^>]*>/i, "")
    .replace(styleTag[0], () => `<style>${css}</style>`)
    .replace(moduleTag[0], () => `<script type="module">${prelude}${code}</script>`);
}

export async function previewDocument(html:string, read:ReadAsset) {
  const map = html.includes('<script type="module"');
  const body = map ? await mapDocument(html, read) : html;
  // The atlas is already a single document. Both formats have one executable
  // script, separate from any inert JSON. Only that script may execute.
  const scripts = [...body.matchAll(/<script(?: type="module")?>([\s\S]*?)<\/script>/g)];
  if (scripts.length !== 1) throw new Error("Unexpected preview format");
  const hash = createHash("sha256").update(scripts[0][1].replace(/\r\n?/g, "\n")).digest("base64");
  const policy = [
    "default-src 'none'", "frame-ancestors 'self'", "base-uri 'none'", "form-action 'none'",
    "sandbox allow-scripts", `script-src 'sha256-${hash}'`, "style-src 'unsafe-inline'",
    "connect-src 'none'", map ? "worker-src data:; img-src data: blob:" : "font-src data:"
  ].join("; ");
  return {body, policy};
}
