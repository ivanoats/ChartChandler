import {useEffect, useRef, useState} from "react";
import styles from "./plan.module.css";

export type Brief = {
  requirements:{
    audience?:string; purpose?:string; needs?:string[]; geography?:{source:string};
    page_budget?:number; layout?:string; priority?:string;
  };
  evidence:{field:string; quote:string}[];
  questions:string[];
  unsupported:string[];
};

const sample = "Help walk leaders trace the trail near streams in Copper Vale. Use two printed pages with large type.";

export default function BriefReader({draft, change}:{draft:Brief|null; change:(next:Brief|null)=>void}) {
  const [text, setText] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const active = useRef<AbortController|null>(null);
  useEffect(() => () => active.current?.abort(), []);

  function edit(next:string) {
    active.current?.abort();
    setPending(false);
    setError("");
    setText(next);
    change(null);
  }

  async function read() {
    const request = new AbortController();
    active.current = request;
    setError("");
    setPending(true);
    try {
      const response = await fetch("/plan/brief", {
        method:"POST", redirect:"error", mode:"same-origin", cache:"no-store",
        headers:{"Content-Type":"application/json"}, body:JSON.stringify({brief:text}),
        signal:AbortSignal.any([request.signal, AbortSignal.timeout(15000)])
      });
      const result = await response.json();
      if (request.signal.aborted) return;
      if (response.status === 422) setError(result.detail);
      else if (!response.ok) throw new Error("Brief unavailable");
      else change(result);
    } catch {
      if (!request.signal.aborted) setError("Check the local factory connection and try again.");
    } finally {
      if (!request.signal.aborted) setPending(false);
    }
  }

  return <section className={styles.brief} aria-label="Brief reader">
    <p>Use fictional examples only. Local rules read the paragraph and save it with the answer on this machine.</p>
    <label>Map brief
      <textarea rows={4} maxLength={8192} value={text} placeholder={sample}
        readOnly={!!draft} onChange={event => edit(event.target.value)}/>
    </label>
    {draft ? <>
      <button type="button" onClick={() => edit(text)}>Edit brief and clear draft</button>
      <p role="status">Draft ready for your review. Check the quotes against the form below.</p>
      <dl>{draft.evidence.map(({field, quote}) =>
        <div key={field}><dt>{field.replace("needs.","").replaceAll("_"," ")}</dt><dd>“{quote}”</dd></div>)}</dl>
      {draft.unsupported.length > 0 && <>
        <strong>Unsupported or conflicting phrases</strong>
        <ul>{draft.unsupported.map(line => <li key={line}>“{line}”</li>)}</ul>
      </>}
      {draft.questions.length > 0 && <>
        <strong>Questions to resolve</strong>
        <ul>{draft.questions.map(line => <li key={line}>{line}</li>)}</ul>
      </>}
    </> : <>
      <div className={styles.actions}>
        <button type="button" disabled={pending || !text.trim()} onClick={read}>Draft requirements</button>
        <button type="button" onClick={() => edit(sample)}>Use example</button>
      </div>
      {pending && <p role="status">Reading brief…</p>}
      {error && <p role="alert">{error}</p>}
    </>}
  </section>;
}
