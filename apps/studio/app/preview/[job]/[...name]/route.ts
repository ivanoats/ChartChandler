export async function GET(request: Request, context: {params:Promise<{job:string;name:string[]}>}) {
  const {job, name} = await context.params;
  const asset = name.join("/");
  const atlas = /^(?:prior-[01]\/)?(?:index\.html|evaluation\.json|atlas\.(?:pdf|json)|page-0[1-6]\.png)$/;
  const standard = /^(?:map\.png|brief\.json|data\.geojson|assets\/(?:licenses\.txt|[\w-]+\.(?:js|css)))$/;
  if (!/^[a-f0-9]{32}$/.test(job) || name.some(part => /[^\w.-]/.test(part)) ||
      !(atlas.test(asset) || standard.test(asset)))
    return new Response(null, {status:404});
  const res = await fetch(`http://127.0.0.1:8000/v1/jobs/${job}/preview/${asset}`, {
    cache:"no-store", redirect:"error", signal:AbortSignal.timeout(5000)
  });
  if (!res.ok) return new Response(null, {status:404});
  return new Response(res.body, {headers:{
    "Content-Type":res.headers.get("Content-Type") ?? "application/octet-stream",
    "Cache-Control":"no-store", "X-Content-Type-Options":"nosniff",
    "Content-Security-Policy":"frame-ancestors 'self'"
  }});
}
