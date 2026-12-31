"use client";

import {useEffect, useRef, useState} from "react";
import {useRouter} from "next/navigation";
import styles from "./JobProgress.module.css";

type Run = {id:string; state:string};
type Stage = {id:number; job:string; state:string; detail:string};
const idleSeconds = 5;
const terminal = new Set(["PACKAGED", "FAILED", "BLOCKED", "CANCELLED"]);

function label(state:string) {
  if (state === "APPROVED") return "Approved to run";
  if (state === "ACCEPTED") return "Automated checks passed";
  return state[0] + state.slice(1).toLowerCase().replaceAll("_", " ");
}

export default function JobProgress({job}:{job:Run}) {
  const router = useRouter();
  const initial = useRef(job.state);
  const [events, setEvents] = useState<Stage[]>([]);
  const [connection, setConnection] = useState<"live"|"idle"|"offline">("live");

  useEffect(() => {
    let stream:EventSource;
    let retry:number | undefined;
    let cursor = 0;
    let unchanged = 0;
    function subscribe() {
      // A fresh EventSource has no Last-Event-ID. Resume at the last complete
      // batch, even if an interrupted response advanced the browser's cursor.
      stream = new EventSource(`/events/${job.id}` + (cursor ? `?after=${cursor}` : ""));
      let ended = false;
      let batch:Stage[] = [];
      function reconnect() {
        stream.close();
        setConnection("offline");
        retry = window.setTimeout(subscribe, 3000);
      }
      stream.onmessage = message => {
        let row:Stage;
        try { row = JSON.parse(message.data); } catch { return reconnect(); }
        if (!row || row.job !== job.id || !Number.isSafeInteger(row.id) ||
            typeof row.state !== "string" || !row.state || typeof row.detail !== "string")
          return reconnect();
        if (row.id > (batch.at(-1)?.id ?? cursor)) batch.push(row);
      };
      stream.addEventListener("replay-end", () => {
        ended = true;
        const latest = batch.at(-1);
        unchanged = latest ? 0 : unchanged + 1;
        // Give active runs the normal 1.5s retry. Slow down quiet queues.
        if (unchanged >= 3) {
          stream.close();
          setConnection("idle");
          retry = window.setTimeout(subscribe, idleSeconds * 1000);
          return;
        }
        setConnection("live");
        if (!latest) return;
        const received = batch;
        batch = [];
        setEvents(history => history.concat(received));
        // Refresh server-rendered previews, evaluations and the recent list
        // once per changed batch. Never refresh on a replay of a finished job.
        if (cursor || initial.current !== latest.state) router.refresh();
        cursor = latest.id;
        if (terminal.has(latest.state)) stream.close();
      });
      stream.onerror = () => {
        // Only a clean batch can safely use the native cursor on reconnect.
        if (!ended || stream.readyState === EventSource.CLOSED) reconnect();
        ended = false;
      };
    }
    subscribe();
    return () => {
      stream.close();
      window.clearTimeout(retry);
    };
  }, [job.id, router]);

  const latest = events.at(-1);
  const state = latest?.state ?? job.state;
  const previous = events.at(-2);
  return <section aria-label="Run progress" data-state={state} className={styles.progress}>
    <div role="status" aria-atomic="true">
      <strong>{label(state)}</strong>
      {latest && <> · {latest.detail}</>}
      {state === "FAILED" && previous && <div>Last recorded step · {label(previous.state)} · {previous.detail}</div>}
      {connection === "idle" && <> · No new events. Checking every {idleSeconds} seconds.</>}
      {connection === "offline" && <span className={styles.warning}>Run updates unavailable. Retrying…</span>}
    </div>
    {events.length > 0 && <details>
      <summary>Run history</summary>
      <ol>
        {events.map(event => <li key={event.id}>{label(event.state)} · {event.detail}</li>)}
      </ol>
    </details>}
  </section>;
}
