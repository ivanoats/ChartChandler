"use client";

import {useEffect, useRef, useState, type FormEvent} from "react";
import type {ReviewedMapSpec as MapSpec} from "../mapspec";
import BriefReader, {type Brief} from "./BriefReader";
import styles from "./plan.module.css";

type Layout = {family:"overview"|"series"; scale:number; page_count:number; frame_pt:number[]};
type Design = Layout & {
  medium:"print"|"web"|"both"; profile_id:string; palette:Record<string,string>; label_pt:number;
  target_path:number[][]; pages:{extent:number[]}[]; source_sha256:string|null;
  crs:string; hierarchy:string[]; reasons:string[];
};
type Proposal = {
  version:"proposal-1"; answers_sha256:string; status:"proposed"|"needs_input"|"blocked"; answers:unknown;
  design:Design|null; alternatives:Layout[]; questions:string[]; next_steps:string[];
};

const needs = {
  orientation:"Orientation", water:"Waterways", woodland:"Woodland", monochrome:"Monochrome",
  paper:"Paper copy", interactive:"Interaction", large_type:"Large type", offline:"Offline use"
};

function answers(form:HTMLFormElement, maxScale:number) {
  const data = new FormData(form);
  const source = data.get("source");
  return {
    audience:data.get("audience"), purpose:data.get("purpose"), needs:data.getAll("needs"),
    geography:{source},
    ...(data.has("stream_clearance") ? {stream_clearance:true} : {}),
    ...(data.has("stream_clearance") && data.has("road_clearance") ? {road_clearance:true} : {}),
    page_budget:Number(data.get("page_budget")), priority:data.get("priority"),
    medium:data.get("medium"), layout:data.get("layout"),
    max_denominator:Number(data.get("max_denominator") || maxScale), min_width_m:Number(data.get("min_width_m") || 0)
  };
}

function PrintClearance({saved}:{saved:FormData|null}) {
  const [streams, setStreams] = useState(!!saved?.has("stream_clearance"));
  const [roads, setRoads] = useState(!!saved?.has("road_clearance"));
  return <>
    <label className={styles.confirm}>
      <input type="checkbox" name="stream_clearance" checked={streams} onChange={event => {
        setStreams(event.target.checked);
        if (!event.target.checked) setRoads(false);
      }}/>
      <span>Keep labels clear of streams
        <small>For print maps with Waterways selected. May add short leader lines.</small>
      </span>
    </label>
    {streams && <label className={styles.confirm}>
      <input type="checkbox" name="road_clearance" checked={roads} onChange={event => setRoads(event.target.checked)}/>
      <span>Also keep labels clear of roads
        <small>Favor short leader lines that avoid crossing roads and streams.</small>
      </span>
    </label>}
  </>;
}

function save(name:string, json:string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([json], {type:"application/json"}));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

function Lines({items}:{items:string[]}) {
  return <ul>{items.map((line,index) => <li key={index}>{line}</li>)}</ul>;
}

function description(layout:Layout) {
  const sheets = layout.page_count === 1 ? "1 sheet" : layout.page_count + " sheets";
  const family = layout.family === "series" ? "Series" : "Overview";
  return `${family} · ${sheets} · 1:${layout.scale.toLocaleString("en-US")}`;
}

function Coverage({design}:{design:Design}) {
  const boxes = design.pages.map(p=>p.extent);
  const [west,south,,north] = boxes[0];
  const east = boxes[boxes.length-1][2];
  const unit = Math.max((east-west)/388, (north-south)/150);
  const x = (v:number) => 210+(v-west-(east-west)/2)/unit;
  const y = (v:number) => 106+(north-v-(north-south)/2)/unit;
  const points = design.target_path.map(([a,b]) => x(a)+","+y(b)).join(" ");
  const label = design.source_sha256 ? "Synthetic trail" : "Requested boundary";
  return <figure className={styles.coverage}>
    <svg viewBox="0 0 420 194" role="img" aria-label={label+" within the proposed sheet frames"}>
      {boxes.map(([l,b,r,t],i)=><g key={i}>
        <rect x={x(l)} y={y(t)} width={(r-l)/unit} height={(t-b)/unit}
              stroke="#193b30" fill="#55877c" fillOpacity=".2"/>
        <text textAnchor="middle" x={x((l+r)/2)} y={y(t)-8} fill="currentColor">{i+1}</text>
      </g>)}
      <polyline points={points} fill="none" stroke="#993715" strokeWidth="2.4" strokeLinejoin="round"/>
    </svg>
    <figcaption>{label} · North up · Sheet coverage</figcaption>
  </figure>;
}

type ProposalResponse = {proposal:Proposal; raw:string};

function MapSpecs({raw, design}:{raw:string; design:Design}) {
  const [drafts, setDrafts] = useState<(MapSpec & {document:string})[]>([]);
  const summary = useRef<HTMLParagraphElement>(null);
  useEffect(() => { if (drafts.length) summary.current?.focus(); }, [drafts]);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const active = useRef<AbortController|null>(null);

  useEffect(() => () => active.current?.abort(), []);

  async function prepare() {
    active.current?.abort();
    const request = new AbortController();
    active.current = request;
    setPending(true);
    setError("");
    try {
      const response = await fetch("/plan/drafts", {
        method:"POST", redirect:"error", mode:"same-origin", cache:"no-store",
        headers:{"Content-Type":"application/json"}, body:raw,
        signal:AbortSignal.any([request.signal, AbortSignal.timeout(15000)])
      });
      const result = await response.json();
      if (request.signal.aborted) return;
      if (response.status === 422 && typeof result.detail === "string") {
        setError(result.detail);
        return;
      }
      const expected = design.medium === "both" ? ["print", "web"] : [design.medium];
      const specs = result.documents.map((document:string) =>
        ({...JSON.parse(document), document})) as (MapSpec & {document:string})[];
      if (!response.ok || !Array.isArray(specs) || specs.length !== expected.length ||
          !expected.every(m => specs.some(d => d.version === "0.2" && d.status === "draft" && d.medium === m)))
        throw new Error("Unexpected drafts");
      setDrafts(specs);
    } catch {
      if (!request.signal.aborted) setError("MapSpecs unavailable. Check the local factory connection and try again.");
    } finally {
      if (!request.signal.aborted) setPending(false);
    }
  }

  const first = drafts[0];
  return <section className={styles.drafts} aria-label="MapSpec review">
    <h3>MapSpec review</h3>
    <p>Each medium needs its own draft and separate CLI approval. Preparing files here creates no registry entry or job.</p>
    {!first && <button type="button" onClick={prepare} disabled={pending}>Prepare MapSpecs</button>}
    {pending && <p role="status">Checking the source and design…</p>}
    {error && <p role="alert">{error}</p>}
    {first && <>
      <p tabIndex={-1} ref={summary} role="status">{drafts.length === 1 ? "One draft ready" : "Two drafts ready"} for review.</p>
      <h4>{first.title}</h4>
      <p>{first.purpose}</p>
      <p><strong>Audience</strong> · {first.audience}</p>
      <p>{description(design)} · {first.style.profile_id} · {design.label_pt} pt labels</p>
      <p>{first.sources[0].uri} · {first.layers.length} layers · {first.sources[0].license}</p>
      <p>Label placement only · Up to {first.limits.max_repairs_per_stage} repairs per stage ·
        {" "}${first.limits.max_cost_usd} cost limit</p>
      {drafts.map(spec => <div key={spec.medium}>
        <p>{spec.print ? `${spec.print.trim_width_in} × ${spec.print.trim_height_in} in · ${spec.print.dpi} dpi · ${spec.print.formats.join(" + ")}`
          : "Offline web map · Keyboard controls and feature details"}</p>
        <button type="button" onClick={() => save(spec.medium + ".mapspec.json", spec.document + "\n")}>
          Download {spec.medium} MapSpec
        </button>
      </div>)}
    </>}
  </section>;
}

function Review({proposal, raw}:ProposalResponse) {
  const {design, status, alternatives} = proposal;
  return <>
    {design ? <>
      <small>Proposed design · Review only</small>
      <h2>{description(design)}</h2>
      <p>{({print:"Print", web:"Web", both:"Print and web"})[design.medium]} · {design.crs} · {" "}
        {design.frame_pt.map(pt => pt/72).join(" × ")} in frame · {design.label_pt} pt labels</p>
      <Coverage design={design}/>
      <div className={styles.colors}>
        {Object.entries(design.palette).map(([name, color]) =>
          <span key={name} style={{backgroundColor:color}} title={name + " " + color} />)}
      </div>
      <p>{design.profile_id} · Reference palette</p>
      <h3>Why this design</h3><Lines items={design.reasons}/>
      <h3>Visual hierarchy</h3><Lines items={design.hierarchy}/>
      {alternatives.length > 0 ?
        <details><summary>Other feasible layouts ({alternatives.length})</summary>
          <Lines items={alternatives.map(description)}/></details> :
        <p>No other layout fits these limits.</p>}
    </> : <>
      <small>Review your requirements</small>
      <h2>{status === "blocked" ? "No layout fits" : "More information needed"}</h2>
      <Lines items={proposal.questions}/>
    </>}
    <h3>Next steps</h3><Lines items={proposal.next_steps}/>
    <button type="button" onClick={() => save("proposal.json", raw)}>Download proposal JSON</button>
    {design && <MapSpecs key={proposal.answers_sha256} raw={raw} design={design}/>}
  </>;
}

export default function Plan({sources, maxScale, maxPages}:{sources:{slug:string;title:string}[]; maxScale:number; maxPages:number}) {
  const [pending, setPending] = useState(false);
  const [usingBrief, setUsingBrief] = useState(false);
  const [brief, setBrief] = useState<Brief|null>(null);
  const form = useRef<HTMLFormElement>(null);
  const reviewed = useRef<HTMLInputElement>(null);
  const [manual, setManual] = useState<FormData|null>(null);
  const values = brief?.requirements;
  const previous = (key:string) => usingBrief ? undefined : manual?.get(key)?.toString();
  const [failure, setFailure] = useState(false);
  const [proposal, setProposal] = useState<ProposalResponse|null>(null);
  const active = useRef<AbortController|null>(null);
  const output = useRef<HTMLElement>(null);

  useEffect(() => () => active.current?.abort(), []);
  useEffect(() => {
    if (proposal || failure) output.current?.focus();
  }, [proposal, failure]);

  function invalidate() {
    active.current?.abort();
    setPending(false);
    setFailure(false);
    setProposal(null);
  }

  async function submit(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();
    invalidate();
    const request = new AbortController();
    active.current = request;
    setPending(true);
    try {
      const response = await fetch("/plan/propose", {
        method:"POST", redirect:"error", mode:"same-origin", cache:"no-store",
        headers:{"Content-Type":"application/json"}, body:JSON.stringify(answers(event.currentTarget, maxScale)),
        signal:AbortSignal.any([request.signal, AbortSignal.timeout(15000)])
      });
      if (!response.ok) throw new Error("Planner unavailable");
      // Preserve the source document. Re-encoding JSON can change decimal values such as 15.0 to 15.
      const raw = await response.text();
      const next:Proposal = JSON.parse(raw);
      if (next.version !== "proposal-1") throw new Error("Unknown proposal version");
      if (!request.signal.aborted) setProposal({raw, proposal:next});
    } catch {
      if (!request.signal.aborted) setFailure(true);
    } finally {
      if (!request.signal.aborted) setPending(false);
    }
  }

  return <main className={styles.plan}>
    <header><a href="/">← Chart Chandler Studio</a><small>Local planning only</small></header>
    <div className={styles.columns}>
      <div className={styles.entry}>
        <h1>Plan a map</h1>
        <div>
          <button type="button" aria-expanded={usingBrief} onClick={() => {
            invalidate();
            setBrief(null);
            if (!usingBrief && form.current) setManual(new FormData(form.current));
            setUsingBrief(!usingBrief);
          }}>{usingBrief ? "Return to manual entry" : "Start from a brief"}</button>
        </div>
        {usingBrief && <BriefReader draft={brief} change={next => {
          invalidate();
          setBrief(next);
        }}/>}
        {(!usingBrief || brief) && <form ref={form} key={usingBrief ? "brief" : "manual"} method="post"
          onSubmit={submit} onChange={event => {
            invalidate();
            if (reviewed.current && event.nativeEvent.target !== reviewed.current) reviewed.current.checked = false;
          }}>
        <label>What should the map help readers do?
          <textarea name="purpose" defaultValue={values?.purpose ?? previous("purpose")} rows={2} maxLength={600} required/>
        </label>
        <label>Who will use it?
          <textarea name="audience" defaultValue={values?.audience ?? previous("audience")} rows={2} maxLength={600} required/>
        </label>
        <fieldset>
          <legend>Reader needs</legend>
          <p>Select at least one. Only checked needs become design constraints.</p>
          <div className={styles.grid}>{Object.entries(needs).map(([value, label]) =>
            <label key={value}><input type="checkbox" name="needs" value={value} defaultChecked={usingBrief ? values?.needs?.includes(value) : manual?.getAll("needs").includes(value)}/>{label}</label>)}
          </div>
        </fieldset>
        <label>Geography
          <select name="source" defaultValue={values?.geography?.source ?? previous("source") ?? ""} required>
            <option value="">Choose a synthetic route</option>
            {sources.map(({slug, title}) =>
              <option key={slug} value={slug}>{title} · Synthetic route</option>)}
          </select>
        </label>
        <div className={styles.grid}>
          <label>Page budget (1–{maxPages})
            <input name="page_budget" defaultValue={values?.page_budget ?? previous("page_budget")} type="number" min="1" max={maxPages} required/>
          </label>
          <label>First priority
            <select name="priority" defaultValue={values?.priority ?? previous("priority")}><option value="detail">Finest detail</option>
              <option value="fewest_pages">Fewest pages</option></select>
          </label>
        </div>
        <details open={!!brief || !!previous("stream_clearance")}>
          <summary>Media, layout and scale limits</summary>
          <div className={styles.grid}>
            <label>Medium<select name="medium" defaultValue={previous("medium")}>
              <option value="auto">Automatic</option><option value="print">Print</option>
              <option value="web">Web</option><option value="both">Print and web</option>
            </select></label>
            <label>Layout<select name="layout" defaultValue={values?.layout ?? previous("layout")}><option value="auto">Automatic</option>
              <option value="overview">Overview</option><option value="series">Series</option>
            </select></label>
            <label>Maximum scale denominator
              <input name="max_denominator" defaultValue={previous("max_denominator")} type="number" min="1" placeholder={String(maxScale)}/>
            </label>
            <label>Minimum width per frame (m)
              <input name="min_width_m" defaultValue={previous("min_width_m")} type="number" min="0" step="any" placeholder="0"/>
            </label>
          </div>
          <PrintClearance saved={usingBrief ? null : manual}/>
        </details>
        {brief && <label className={styles.confirm}>
          <input ref={reviewed} type="checkbox" required/>
          I reviewed the answers, defaults and any unsupported requests.
        </label>}
        <div className={styles.actions}>
          <button type="submit" disabled={pending}>{brief ? "Confirm and propose design" : "Propose design"}</button>
          <button type="button" onClick={e => {
            const target = e.currentTarget.form;
            if (target?.reportValidity()) save("requirements.json", JSON.stringify(answers(target, maxScale), null, 2) + "\n");
          }}>Download answers JSON</button>
        </div>
        </form>}
      </div>
      <section className={styles.result} tabIndex={-1} ref={output} aria-label="Design review">
        {proposal ? <Review {...proposal}/> : failure ?
          <p role="alert">The local planner did not return a proposal. Check the factory connection and try again.</p> :
          pending ? <p role="status">Checking layouts…</p> : <>
            <small>Design review</small>
            <h2>What fits on the page?</h2>
            <svg viewBox="0 0 420 164" role="img" aria-label="Example frame sizes. A landscape overview and two overlapping portrait sheets.">
              <g stroke="#193b30" fill="#55877c" fillOpacity=".18" strokeWidth="1.5">
                <rect x="18" y="20" width="150" height="95"/>
                <rect x="220" y="3" width="95" height="130"/>
                <rect x="296" y="3" width="95" height="130"/>
              </g>
              <g textAnchor="middle" fontSize="17" fontFamily="Georgia, serif" fill="currentColor">
                <text x="93" y="156">Overview</text><text x="305.5" y="156">Series</text>
              </g>
            </svg>
            <p>Set the maximum number of map sheets, including reference views for web maps.
              The planner compares a landscape overview with overlapping portrait sheets.</p>
            <p>Review scale, palette and label priorities here. If the area won’t fit, you’ll see which limits to reconsider.</p>
            <p>Changing an answer clears the proposal. Download a copy first to compare revisions.</p>
          </>}
      </section>
    </div>
    <footer>Planning creates no job and grants no approval to render or publish.</footer>
  </main>;
}
