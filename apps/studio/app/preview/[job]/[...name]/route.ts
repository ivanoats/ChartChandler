import {factoryUrl} from "../../../factory";
import {previewDocument} from "../../document";

const headers = {
  "Cache-Control":"no-store", "X-Content-Type-Options":"nosniff", "Referrer-Policy":"no-referrer",
  "Content-Security-Policy":"default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'"
};

export async function GET(request: Request, context: {params:Promise<{job:string;name:string[]}>}) {
  const {job, name} = await context.params;
  const asset = name.join("/");
  const atlas = /^(?:prior-[01]\/)?(?:index\.html|evaluation\.json|atlas\.(?:pdf|json)|page-0[1-6]\.png)$/;
  const standard = /^(?:map\.png|brief\.json|data\.geojson|assets\/(?:licenses\.txt|[\w-]+\.(?:js|css)))$/;
  if (!/^[a-f0-9]{32}$/.test(job) || name.some(part => /[^\w.-]/.test(part)) ||
      !(atlas.test(asset) || standard.test(asset)))
    return new Response(null, {status:404});
  const load = (file:string) => fetch(factoryUrl(`jobs/${job}/preview/${file}`), {
    cache:"no-store", redirect:"error", signal:AbortSignal.timeout(5000)
  });
  try {
    const res = await load(asset);
    if (res.status === 404) return new Response("Preview unavailable.", {status:404, headers});
    if (!res.ok) throw new Error("Preview request failed");
    if (asset.endsWith("index.html")) {
      const {body, policy} = await previewDocument(await res.text(), async file => {
        const response = await load(file);
        if (!response.ok) throw new Error("Missing preview asset");
        return response.text();
      });
      return new Response(body, {headers:{...headers,
        "Content-Type":"text/html; charset=utf-8", "Content-Security-Policy":policy
      }});
    }
    return new Response(res.body, {headers:{...headers,
      "Content-Type":res.headers.get("Content-Type") ?? "application/octet-stream"
    }});
  } catch {
    return new Response("Preview unavailable. Check the local factory API and try again.", {
      status:502, headers:{...headers, "Content-Type":"text/plain; charset=utf-8"}
    });
  }
}
