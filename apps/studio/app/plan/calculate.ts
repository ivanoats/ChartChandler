import {factoryUrl} from "../factory";
import Ajv2020 from "ajv/dist/2020";
import schema from "../../../../spec/intake/proposal.schema.json";

import overlay from "../../../../spec/v0.2/mapspec.overlay.json";
import mapspec from "../../../../spec/mapspec.schema.json";

const ajv = new Ajv2020({strict:true});
const proposal = ajv.compile(schema);
const reviewed = ajv.compile({...mapspec, properties:{...mapspec.properties, ...overlay},
  required:[...mapspec.required, "reviewed_proposal"]});

function validDrafts(value:unknown) {
  if (!value || typeof value !== "object" || !("documents" in value) || Object.keys(value).length !== 1)
    return false;
  const docs = value.documents;
  return Array.isArray(docs) && docs.length >= 1 && docs.length <= 2 &&
    docs.every(doc => typeof doc === "string" && reviewed(JSON.parse(doc)));
}
const headers = {"Cache-Control": "no-store"};

// The browser may request two stateless calculations. Neither registers a draft.
// Never forward cookies, user-selected paths, credentials or redirects.
export async function calculate(request: Request, operation: "proposals" | "proposal-drafts") {
  const host = request.headers.get("host") ?? "";
  const origin = request.headers.get("origin");
  if (!/^(localhost|127\.0\.0\.1|\[::1\])(:\d{1,5})?$/.test(host)
      || origin !== "http://" + host) return new Response(null, {status:403});
  if (request.headers.get("content-type")?.split(";")[0] !== "application/json")
    return new Response(null, {status:415});
  const length = request.headers.get("content-length") ?? "";
  if (request.headers.has("transfer-encoding") || !/^\d{1,6}$/.test(length) || Number(length) > 65536)
    return new Response(null, {status:413});
  const body = await request.arrayBuffer();
  if (body.byteLength !== Number(length)) return new Response(null, {status:400});
  try {
    const response = await fetch(factoryUrl(operation === "proposals" ? operation : "proposal-drafts?version=0.2"), {
      method:"POST", headers:{"Content-Type":"application/json"}, body,
      cache:"no-store", redirect:"error", signal:AbortSignal.timeout(5000)
    });
    if (response.status === 422) {
      const {detail} = await response.json();
      return Response.json({detail:typeof detail === "string" ? detail : "Review the proposal."}, {headers,status:422});
    }
    if (!response.ok) return new Response(null, {status:502});
    // Preserve Python's canonical numeric distinctions (e.g. 500000.0).
    const raw = await response.text();
    const validate = operation === "proposals" ? proposal : validDrafts;
    if (validate(JSON.parse(raw))) {
      return new Response(raw, {headers:{...headers, "Content-Type":"application/json"}});
    }
  } catch { /* Local API offline, timed out or returned an unknown format. */ }
  return new Response(null, {status:502});
}
