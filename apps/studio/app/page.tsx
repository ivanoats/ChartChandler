import {redirect} from "next/navigation";
import {factoryOrigin, factoryUrl} from "./factory";
import JobProgress from "./JobProgress";
import type {ChartChandlerMapSpecV01} from "../../../spec/mapspec";

export const dynamic = "force-dynamic";
type Draft = {id:string; spec_sha256:string; spec:ChartChandlerMapSpecV01};
type Job = {id:string; spec_sha256:string; state:string; completed:string[]};
type Check = {id:string; verdict:string; observation:string};
type Decision = {round:number; overrides:{placement?:string}; failures:string[]};
type Atlas = {pages:{scale:number}[]};
type Query = {run?:string; sheet?:string; prior?:string};

async function registry<T>(path:string):Promise<T | null> {
  try {
    const response = await fetch(factoryUrl(path), {
      cache:"no-store", redirect:"error", signal:AbortSignal.timeout(3000)
    });
    if (response.ok) return await response.json();
  } catch { /* Display a local connection notice. */ }
  return null;
}

async function AtlasReview({job, spec, query}:{job:Job; spec:ChartChandlerMapSpecV01; query:Query}) {
  const base = `jobs/${job.id}`;
  const current = job.completed.includes("render");
  const archived = [0,1].filter(i => job.completed.includes(`render-${i}`));
  const prior = archived.find(i => String(i) === query.prior) ?? archived[0];
  const [atlas, status, reports] = await Promise.all([
    current || prior !== undefined
      ? registry<Atlas>(`${base}/preview/${current ? "" : `prior-${prior}/`}atlas.json`) : null,
    registry<{decisions?:Decision[]}>(base),
    Promise.all(archived.map(i => registry<{checks:Check[]}>(`${base}/preview/prior-${i}/evaluation.json`)))
  ]);
  const pages = atlas?.pages ?? [];
  const selected = pages.findIndex((_,i) => String(i+1) === query.sheet);
  const sheet = selected < 0 ? 1 : selected + 1;
  const link = (n:number, previous?:number) =>
    `?run=${job.id}&sheet=${n}&prior=${previous ?? 0}#atlas`;
  const print = spec.medium === "print";
  const label = (i:number) => i === 0 ? "Original" : `Revision ${i}`;
  const preview = (i?:number) => {
    const prefix = `/preview/${job.id}/${i === undefined ? "" : `prior-${i}/`}`;
    const heading = i === undefined ? "Current" : label(i);
    const title = `${heading} · ${spec.title} · Sheet ${sheet}`;
    const web = `${prefix}index.html?sheet=${sheet}`;
    return <figure>
      <figcaption><strong>{heading}</strong>
        <a href={print ? `${prefix}atlas.pdf#page=${sheet}` : web}
           aria-label={`Open ${heading.toLowerCase()} ${print ? "PDF" : "map"}`}>
          {print ? "Open PDF" : "Open map"}
        </a>
      </figcaption>
      {print ? <img alt={title} src={`${prefix}page-${String(sheet).padStart(2,"0")}.png`}/> :
        <iframe title={title} src={web} sandbox="allow-scripts"/>}
    </figure>;
  };

  return <section className="atlas" id="atlas" aria-label="Atlas review">
    <h3>{archived.length ? "Cartographic repair" : "Atlas proof"}</h3>
    <p className="unverified">Owner review required. Automated checks alone cannot approve this atlas.</p>
    {archived.map((i,j) => {
      const decision = status?.decisions?.find(d => d.round === i+1);
      const placement = decision?.overrides.placement;
      const change = placement === "leaders" ? "Use leader lines" :
        placement === "alternates" ? "Try alternate label positions" : "Revise label placement";
      const failures = reports[j]?.checks.filter(c => c.verdict === "fail");
      return <div className="decision" key={i}>
        <strong>Repair {i+1} · {change}</strong>
        {failures?.length ? failures.map(c => <div key={c.id}>{label(i)} · {c.id} · {c.observation}</div>) :
          <div>{decision?.failures.join(", ")} · Earlier evaluation unavailable</div>}
      </div>;
    })}
    {pages.length < 1 || pages.length > 6 ? <p>Atlas sheets unavailable. Check the run status and refresh.</p> :
      <>
        {archived.length > 1 && <nav aria-label="Compare current sheet with">
          <strong>Compare with</strong>
          {archived.map(i => <a key={i} href={link(sheet,i)}
            aria-current={i===prior ? "true" : undefined}>{label(i)}</a>)}
        </nav>}
        <nav aria-label="Atlas sheets">
          <strong>Sheet</strong>
          {pages.map((_,i) => <a key={i} href={link(i+1,prior)}
            aria-label={`Sheet ${i+1}`} aria-current={i+1===sheet ? "page" : undefined}>
            {String(i+1).padStart(2,"0")}</a>)}
          {print && <span>1:{pages[sheet-1].scale.toLocaleString("en-US")}</span>}
        </nav>
        <div className="proofs">
          {prior !== undefined && preview(prior)}
          {current ? preview() : <p>The current render is unavailable.</p>}
        </div>
      </>}
  </section>;
}

export default async function Studio({searchParams}:{searchParams:Promise<Query>}) {
  const [drafts, jobs, query] = await Promise.all([
    registry<Draft[]>("drafts"), registry<Job[]>("recent"), searchParams
  ]);
  const available = Array.isArray(jobs) && Array.isArray(drafts);
  // Bind the route before subscribing. A newer job must not steal this run
  // when an event refreshes the server-rendered report and previews.
  if (available && jobs.length && !query.run) {
    const params = new URLSearchParams({run:jobs[0].id});
    if (query.sheet) params.set("sheet", query.sheet);
    if (query.prior) params.set("prior", query.prior);
    redirect("/?" + params);
  }
  const selected = available ? jobs.find(job => job.id === query.run) : undefined;
  const brief = (job:Job) => drafts?.find(d => d.spec_sha256 === job.spec_sha256)?.spec;
  const spec = selected && brief(selected);
  const report = selected?.completed.includes("evaluate")
    ? await registry<{checks:Check[]}>(`jobs/${selected.id}/preview/evaluation.json`) : null;
  let notice;
  if (!available) {
    try {
      notice = `Start the local factory API at ${factoryOrigin()} and reload the registry.`;
    } catch {
      notice = "Check CHART_CHANDLER_API_URL. The local factory API needs a loopback HTTP address.";
    }
  }
  return <main>
    <header><h1>Chart Chandler</h1><span>Local studio &nbsp; / &nbsp; {available ? "Connected" : "Offline"}</span></header>
    <a className="start-plan" href="/plan">Plan a map from reader requirements →</a>
    {!available ? <p role="alert">{notice}</p> :
    <div className="workspace">
      <aside><h2>Recent runs</h2>
        {!jobs.length && <p>No runs yet.</p>}
        {jobs.map(j => <a key={j.id} href={`?run=${j.id}`} aria-current={j === selected ? "page" : undefined}>
          <b>{brief(j)?.title ?? j.id.slice(0,8)}</b>
          <small>{brief(j)?.medium} &nbsp; / &nbsp; {j.state.toLowerCase()} &nbsp; / &nbsp; {j.id.slice(0,8)}</small>
        </a>)}
        <h2>Registered briefs</h2>
        {!drafts.length && <p>No drafts registered.</p>}
        {drafts.map(d => <details key={d.id}><summary>{d.spec.title} · {d.spec.medium}</summary>
          <p>{d.spec.purpose}</p><p>{d.spec.medium_rationale}</p>
          <small>Draft ID</small><code>{d.id}</code><small>Review hash</small><code>{d.spec_sha256}</code>
        </details>)}
      </aside>
      {selected && spec ? <article>
        <small>{spec.medium} &nbsp; / &nbsp; {spec.geography.crs}</small>
        <h2>{spec.title}</h2><p>{spec.purpose}</p>
        <JobProgress key={selected.id} job={selected}/>
        {spec.style.profile_id.startsWith("atlas-")
          ? <AtlasReview job={selected} spec={spec} query={query}/>
          : selected.completed.includes("render") && (spec.medium === "print"
          ? <img src={`/preview/${selected.id}/map.png`} alt={`Print proof of ${spec.title}`}/>
          : <iframe title={`Interactive preview of ${spec.title}`} src={`/preview/${selected.id}/index.html`} sandbox="allow-scripts"/>)}
        <h3>Independent checks</h3>
        {!report ? <p>{selected.completed.includes("evaluate")
          ? "The evaluation could not be loaded. Check the local factory API and reload."
          : "No evaluation was recorded for this run."}</p> :
          report.checks.map(c => <div className="check" key={c.id}>
            <strong>{c.id}</strong><span className={c.verdict}>{c.verdict}</span><span>{c.observation}</span>
          </div>)}
      </article> : query.run || selected ? <article>
        <h2>Run unavailable</h2>
        {selected ? <JobProgress key={selected.id} job={selected}/> : null}
        <p>Choose a recent run with a registered brief.</p>
      </article> : <article>
        <small>Getting started</small><h2>Begin with a brief</h2>
        <p>Describe what the reader needs to do, then review the proposed medium, geography and sources.</p>
        <p>Try the fictional guidebook interview from the project root.</p>
        <code>uv run --project services/factory chart-chandler interview tests/intake/brief.json</code>
        <p>Register a sample brief for review.</p>
        <code>uv run --project services/factory chart-chandler draft examples/fictional-print.json</code>
        <p>Approval and execution are available only in the local CLI.</p>
      </article>}
    </div>}
    <footer>Read-only registry · Live updates for the selected run · Local candidates are for testing only.</footer>
  </main>;
}
