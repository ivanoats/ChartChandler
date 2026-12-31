import {factoryUrl} from "../../factory";

const headers = {
  "Cache-Control":"no-store, no-transform",
  "X-Content-Type-Options":"nosniff",
  "Content-Security-Policy":"default-src 'none'; frame-ancestors 'none'"
};

export async function GET(request:Request, context:{params:Promise<{job:string}>}) {
  const {job} = await context.params;
  if (!/^[a-f0-9]{32}$/.test(job)) return new Response(null, {status:404, headers});
  // Native retries may have advanced beyond the explicit reconnect cursor.
  const cursor = request.headers.get("Last-Event-ID") ?? new URL(request.url).searchParams.get("after");
  if (cursor !== null && (!/^\d{1,19}$/.test(cursor) || BigInt(cursor) >= 2n ** 63n))
    return new Response(null, {status:400, headers});

  try {
    const response = await fetch(factoryUrl(`jobs/${job}/events`), {
      cache:"no-store", redirect:"error", signal:AbortSignal.timeout(5000),
      headers:cursor === null ? {} : {"Last-Event-ID":cursor}
    });
    if (response.status === 404) return new Response(null, {status:404, headers});
    if (response.ok && response.headers.get("Content-Type")?.split(";")[0] === "text/event-stream") {
      // FastAPI returns finite batches. Mark a clean EOF so the client can tell
      // the expected EventSource reconnect from an interrupted response.
      const batch = await response.text();
      return new Response(batch + "event: replay-end\ndata: {}\n\n", {
        headers:{...headers, "Content-Type":"text/event-stream; charset=utf-8"}
      });
    }
  } catch { /* The local registry is unavailable. */ }
  return new Response("Could not load run history from the local API.", {status:502, headers});
}
