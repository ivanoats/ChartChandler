import {createHash} from "node:crypto";

type ReadAsset = (name:string) => Promise<string>;

export class PreviewFormatError extends Error {}

// Count decoded bytes across all parts of one HTML response. Content-Length
// may be absent or describe compressed bytes. PDFs and PNGs stream separately.
export function previewReader() {
  let remaining = 8 * 1024 * 1024;
  return async (response:Response) => {
    if (!response.body) throw new PreviewFormatError("Empty preview asset");
    const bounded = response.body.pipeThrough(new TransformStream<Uint8Array, Uint8Array>({
      transform(chunk, controller) {
        remaining -= chunk.byteLength;
        if (remaining < 0) throw new PreviewFormatError("Preview exceeds 8 MiB");
        controller.enqueue(chunk);
      }
    }));
    return new Response(bounded).text();
  };
}

const moduleTag = /<script\b[^>]*\stype\s*=\s*["']module["'][^>]*>\s*<\/script>/gi;
const styleTag = /<link\b[^>]*\srel\s*=\s*["']stylesheet["'][^>]*>/gi;

// A sandboxed document has an opaque origin. Package the checkpoint's actual
// Vite assets in memory instead of granting CORS access to local job data.
// A module-local fetch binding also works with already rendered maps. MapLibre
// builds its own data: worker in an opaque origin. No global APIs are changed.
async function mapDocument(html:string, read:ReadAsset) {
  // Accept reordered attributes and optional crossorigin on the Vite entry.
  // Only the two generated relative asset paths may reach the registry.
  const modules = html.match(moduleTag) ?? [];
  const styles = html.match(styleTag) ?? [];
  const js = modules[0]?.match(/\ssrc\s*=\s*["']\.\/(assets\/[\w-]+\.js)["']/i)?.[1];
  const sheet = styles[0]?.match(/\shref\s*=\s*["']\.\/(assets\/[\w-]+\.css)["']/i)?.[1];
  if (modules.length !== 1 || styles.length !== 1 || !js || !sheet)
    throw new PreviewFormatError("Missing or ambiguous map assets");
  const [code, css, brief, data] = await Promise.all([
    read(js), read(sheet), read("brief.json"), read("data.geojson")
  ]);
  const worker = code.match(/maplibre-gl-worker-[\w-]+\.js/)?.[0];
  if (!worker || /<\/script|<!--/i.test(code) || /<\/style/i.test(css))
    throw new PreviewFormatError("Unsupported map bundle");
  const source = await read("assets/" + worker);
  const files = JSON.stringify({"brief.json":brief, "data.geojson":data, [worker]:source}).replaceAll("<", "\\u003c");
  // The bundle runs in its own function scope so its declarations cannot
  // collide with the helper bindings, even after a minifier upgrade.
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
    .replace(styles[0], () => `<style>${css}</style>`)
    .replace(modules[0], () => `<script type="module">${prelude}await (async () => {\n${code}\n})();</script>`);
}

export async function previewDocument(html:string, read:ReadAsset) {
  const map = Boolean(html.match(moduleTag));
  const body = map ? await mapDocument(html, read) : html;
  // The atlas is already a single document. Both formats have one executable
  // script, separate from any inert JSON. Only that script may execute.
  const scripts = [...body.matchAll(/<script(?: type="module")?>([\s\S]*?)<\/script>/g)];
  if (scripts.length !== 1 || !scripts[0][1].trim()) throw new PreviewFormatError("Unexpected preview format");
  const hash = createHash("sha256").update(scripts[0][1].replace(/\r\n?/g, "\n")).digest("base64");
  const policy = [
    "default-src 'none'", "frame-ancestors 'self'", "base-uri 'none'", "form-action 'none'",
    "sandbox allow-scripts", `script-src 'sha256-${hash}'`, "style-src 'unsafe-inline'",
    "connect-src 'none'", map ? "worker-src data:; img-src data: blob:" : "font-src data:"
  ].join("; ");
  return {body, policy};
}
