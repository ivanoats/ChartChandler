import {factoryUrl} from "../factory";
import Ajv2020 from "ajv/dist/2020";
import requirements from "../../../../spec/intake/requirements.schema.json";
import catalog from "../../../../spec/atlas-catalog.json";
import schema from "../../../../spec/intake/proposal.schema.json";

import overlay from "../../../../spec/v0.2/mapspec.overlay.json";
import mapspec from "../../../../spec/mapspec.schema.json";

const ajv = new Ajv2020({strict:true});
const proposal = ajv.compile(schema);
const {audience, purpose, page_budget, layout, priority, needs} = requirements.properties;
const sources = Object.entries(catalog.sources).filter(([,source]) => source.group === "standard").map(([key]) => key);
const strings = {type:"array", items:{type:"string"}};
const brief = ajv.compile({
  type:"object", additionalProperties:false,
  required:["version","status","advisory_only","requirements","evidence","questions","unsupported","turn"],
  properties:{
    version:{const:"brief-1"}, status:{enum:["draft","needs_input"]}, advisory_only:{const:true},
    requirements:{type:"object", additionalProperties:false, properties:{
      audience, purpose, page_budget, layout, priority, needs,
      geography:{type:"object", additionalProperties:false, required:["source"], properties:{source:{enum:sources}}}
    }},
    evidence:{type:"array", items:{type:"object", required:["field","quote"], additionalProperties:false,
      properties:{field:{type:"string"},quote:{type:"string"}}}},
    questions:strings, unsupported:strings,
    turn:{type:"object", required:["request_sha256"], properties:{request_sha256:{type:"string", pattern:"^[0-9a-f]{64}$"}}}
  }
});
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

// The brief reader saves local evidence. No operation here registers a draft.
// Never forward cookies, user-selected paths, credentials or redirects.
export async function calculate(request: Request, operation: "briefs" | "proposals" | "proposal-drafts") {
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
    const response = await fetch(factoryUrl(operation === "proposal-drafts" ? "proposal-drafts?version=0.2" : operation), {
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
    const validate = operation === "briefs" ? brief : operation === "proposals" ? proposal : validDrafts;
    if (validate(JSON.parse(raw))) {
      return new Response(raw, {headers:{...headers, "Content-Type":"application/json"}});
    }
  } catch { /* Local API offline, timed out or returned an unknown format. */ }
  return new Response(null, {status:502});
}
