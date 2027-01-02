"""Offline visual tasks. Only the reader's own public trials enter the page."""
import json


def render(packet):
    encoded = json.dumps(packet, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return _PAGE.replace("__PACKET__", encoded.replace("<", r"\u003c")).encode("utf-8")


_PAGE = r"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">
<title>Map reading · Offline study</title>
<style>
*{box-sizing:border-box}
[hidden]{display:none!important}
:root{--ink:#183438;--pine:#135e54;--line:#bdccc7;--pale:#e0eee7}
body{margin:0;background:#f8f8f4;color:var(--ink);font:16px/1.5 system-ui,sans-serif}
header,.tools,.buttons,.chooser{display:flex;align-items:center;flex-wrap:wrap;gap:.5rem}
header{background:white;border-bottom:1px solid var(--line);padding:12px 3vw;justify-content:space-between}
header strong{font:600 20px Georgia,serif}
.counter{font-size:.9rem;font-variant-numeric:tabular-nums}
progress{display:block;accent-color:var(--pine);width:100%;height:6px}
main{padding:0 clamp(12px,3vw,56px) 24px}
button{padding:9px 15px;border:1px solid #8ca6a3;background:white;color:var(--ink);font:600 .95rem/1.35 system-ui,sans-serif;
border-radius:6px;cursor:pointer;min-height:44px;overflow-wrap:anywhere}
.primary{background:var(--pine);color:white;border-color:var(--pine)}
button:enabled:hover{background:var(--pale);color:var(--ink);border-color:var(--pine)}
button:disabled{cursor:default;opacity:.45}
button:focus-visible,.frame:focus-visible{outline:3px solid #b94809;outline-offset:3px}
h1,h2{font:normal clamp(26px,3.6vw,45px)/1.15 Georgia,serif;margin:10px 0 20px;text-wrap:balance}
#break{max-width:620px;margin:clamp(18px,10vh,108px) auto 0}
#break p{max-width:56ch}
.eyebrow{font-size:.78rem;color:var(--pine);text-transform:uppercase;letter-spacing:.12em;font-weight:700}
.buttons{margin:24px 0 16px;padding-top:20px;border-top:1px solid var(--line)}
#storage,#message,.hint{font-size:.9rem;color:#415c5b;margin:6px 0}
#message:not(:empty),#error:not(:empty){padding:10px 12px;background:#ffecd1;color:var(--ink)}
.tools{justify-content:space-between;margin:12px 0 6px}
.tools button{padding:4px 10px;min-width:40px;min-height:38px}
#task{font-size:clamp(22px,2.2vw,32px);margin:7px 0 12px;overflow-wrap:anywhere}
#maps{display:grid;gap:1vw}
#maps.pair{grid-template-columns:repeat(2,minmax(0,1fr))}
figure{margin:0;min-width:0}
figcaption{font-size:.9rem;font-weight:700;text-align:center;margin-bottom:4px}
.frame{height:clamp(250px,calc(100dvh - 338px),74vw);background:#e9ece7;position:relative;overflow:hidden;user-select:none}
.pair .frame{height:clamp(215px,calc(100dvh - 376px),39vw)}
img{display:block;position:absolute;left:50%;top:50%;max-height:100%;max-width:100%;width:100%;height:auto;object-fit:contain;pointer-events:none}
.zoomed .frame{cursor:grab;touch-action:none}
.zoomed .frame:active{cursor:grabbing}
#question{font-weight:650;margin:12px 0 7px}
#answers{display:flex;gap:8px;flex-wrap:wrap}
#answers button{flex:1 1 128px;min-width:0}
@media(max-width:720px){
 header{padding:10px 12px}header strong{font-size:18px}
 #maps.pair{grid-template-columns:1fr;gap:12px}
 .pair .frame,.frame{height:clamp(175px,65vw,56dvh)}
 .tools{margin-top:6px}.hint{font-size:.82rem}
 #answers button{flex-basis:115px}
}
</style>
<header><strong>Map reading</strong>
<div class="counter"><div id="count"></div><progress id="progress" aria-label="Questions answered"></progress></div></header>
<main>
  <noscript>Open this file in a browser with JavaScript enabled.</noscript>
  <section id="break">
    <div class="eyebrow">Offline study</div>
    <h1 id="heading" tabindex="-1"></h1>
    <p id="instructions"></p>
    <p id="privacy">Participation is optional. Your choices and active time on each question stay on this device.
      You can stop between questions. Download a copy before closing. Sharing the file is up to you.</p>
    <div class="buttons">
      <button class="primary" id="start" disabled>Start</button>
      <button id="save">Save responses</button>
      <input type="file" id="file" accept=".json,application/json" hidden>
      <button id="load">Load responses</button>
    </div>
    <p id="storage"></p><p id="message" role="status"></p>
  </section>
  <section id="trial" hidden>
    <div class="tools">
      <span class="eyebrow" id="step"></span>
      <div class="chooser">
        <button id="less" aria-label="Zoom out">−</button>
        <span id="zoom" aria-live="polite"></span>
        <button id="more" aria-label="Zoom in">+</button>
        <button id="fit">Fit</button>
      </div>
    </div>
    <h1 id="task" tabindex="-1"></h1>
    <div id="maps"></div>
    <p class="hint" id="hint"></p>
    <p id="question"></p>
    <div role="group" aria-labelledby="question" id="answers"></div>
  </section>
  <p id="error" role="alert"></p>
</main>
<script id="packet" type="application/json">__PACKET__</script>
<script>
"use strict";
const el = id => document.getElementById(id);
const payload = el("packet").textContent;
const {version,study,mode,trials} = JSON.parse(payload);
let packetDigest, needsRestore = false;
const paired = mode === "preference";
const key = version + ":" + study;
const limit = 86400000;
const labels = [["left","Map A"],["right","Map B"],["equal","Both equally"],["neither","Neither"]];
const options = trial => [...(paired ? labels : trial.choices.map(c => [c,c])),["unsure","Unsure"]];
let answers = [], elapsed = 0, saved = null, storage = true, conflict = false;
const response = () => ({version,study,packet_sha256:packetDigest,answers});
const finished = () => answers.length === trials.length;
const validTime = n => Number.isInteger(n) && n >= 0 && n <= limit;
function valid(row,i){
  return row && row.id === trials[i].id && Object.keys(row).length === 3 &&
    validTime(row.ms) && options(trials[i]).some(([value]) => value === row.choice);
}
function checked(data){
  if(!data || data.version !== version || data.study !== study || data.packet_sha256 !== packetDigest || Object.keys(data).length !== 4 ||
     !Array.isArray(data.answers) || data.answers.length > trials.length || !data.answers.every(valid))
    throw new Error("Wrong responses");
  return data.answers;
}
function resume(){
  try{
    saved = localStorage.getItem(key);
    if(saved === null) return;
    const stored = JSON.parse(saved);
    if(!validTime(stored.elapsed)) throw new Error("Invalid duration");
    answers = checked(stored.data);
    elapsed = stored.elapsed;
  }catch{
    if(saved === null){storage = false;return;}
    needsRestore = true;
    el("error").textContent = "Earlier answers could not be restored. Load your latest saved responses. If you have no copy, stop and tell the organizer.";
  }
}
function persist(){
  if(!storage || conflict) return;
  try{
    if(localStorage.getItem(key) !== saved){
      conflict = true;
      el("error").textContent = "This study changed in another tab. Close this tab and reopen the saved study.";
      el("start").disabled = el("load").disabled = el("save").disabled = true;
      return;
    }
    const next = JSON.stringify({data:response(),elapsed});
    localStorage.setItem(key,next);
    saved = next;
  }catch{storage = false;}
}
function showBreak(){
  el("trial").hidden = true;
  el("maps").replaceChildren();
  el("answers").replaceChildren();
  el("break").hidden = false;
  el("count").textContent = answers.length + " of " + trials.length + " answered";
  el("progress").value = answers.length;
  el("heading").textContent = finished() ? "You’ve finished" : answers.length ? "Ready for the next question?" :
    paired ? "Which map would you use?" : "Read a map and choose an answer";
  const intro = paired ? "Compare the two maps for each task. Choose which one you would use." :
    "Use one map at a time to answer each question.";
  el("instructions").textContent = finished() ? "Save your responses and keep your copy private. This file sends nothing automatically." :
    intro + " This is a visual task. Each choice is final, including Unsure. The timer starts when the map appears.";
  el("start").textContent = answers.length || elapsed ? "Continue" : "Start";
  el("start").disabled = conflict || needsRestore;
  el("start").hidden = finished();
  el("save").hidden = !answers.length;
  el("save").classList.toggle("primary", finished());
  el("load").hidden = finished();
  el("storage").textContent = storage ? "Progress stays in this browser. Use one tab and a private profile." :
    "Browser storage unavailable. Save after each question to keep your progress.";
  window.scrollTo(0,0);
  el("heading").focus({preventScroll:true});
}

let scale = 1, x = 0, y = 0, drag;
function move(dx=0,dy=0){
  const images = document.querySelectorAll("#maps img");
  if(!images.length) return;
  const first = images[0], frame = first.parentElement;
  const fit = Math.min(frame.clientWidth / first.naturalWidth, frame.clientHeight / first.naturalHeight);
  function bounded(n,size,span){
    const edge = Math.max(0,(size * fit * scale - span) / 2);
    return Math.min(edge, Math.max(-edge,n));
  }
  x = bounded(x + dx,first.naturalWidth,frame.clientWidth);
  y = bounded(y + dy,first.naturalHeight,frame.clientHeight);
  for(const img of images) img.style.transform = `translate(-50%,-50%) translate(${x}px,${y}px) scale(${scale})`;
}
function zoom(next){
  const before = scale;
  scale = Math.min(8,Math.max(1,next));
  x *= scale / before; y *= scale / before;
  el("maps").classList.toggle("zoomed",scale > 1);
  el("zoom").textContent = Math.round(scale * 100) + "%";
  el("less").disabled = el("fit").disabled = scale === 1;
  el("more").disabled = scale === 8;
  move();
}
el("less").onclick = () => zoom(scale / 1.5);
el("more").onclick = () => zoom(scale * 1.5);
el("fit").onclick = () => zoom(1);
window.addEventListener("resize",() => move());
function mount(image,i){
  const figure = document.createElement("figure");
  const name = paired ? ["Map A","Map B"][i] : "Map";
  if(paired){
    const caption = document.createElement("figcaption");
    caption.textContent = name;
    figure.append(caption);
  }
  const frame = document.createElement("div");
  frame.className = "frame";
  frame.tabIndex = 0;
  frame.setAttribute("role","group");
  frame.setAttribute("aria-label",name);
  frame.setAttribute("aria-describedby","hint");
  frame.onpointerdown = e => {
    if(scale === 1 || !e.isPrimary || e.button !== 0) return;
    frame.setPointerCapture(e.pointerId);
    drag = e;
  };
  frame.onpointermove = e => {
    if(!drag || drag.pointerId !== e.pointerId) return;
    move(e.clientX - drag.clientX,e.clientY - drag.clientY);
    drag = e;
  };
  frame.onlostpointercapture = () => {drag = null;};
  frame.onkeydown = e => {
    const d = {ArrowUp:[0,45],ArrowDown:[0,-45],ArrowRight:[-45,0],ArrowLeft:[45,0]}[e.key];
    if(scale > 1 && d){e.preventDefault();move(...d);}
  };
  image.alt = name + ", fictional geography for question " + (answers.length + 1);
  image.setAttribute("aria-describedby","task");
  frame.append(image);
  figure.append(frame);
  el("maps").append(figure);
}

// Count visible, focused intervals only. Exclude suspended gaps and long idle periods.
let running = false, last = 0, until = 0;
function tick(){
  const now = performance.now();
  const delta = Math.round(Math.min(now,until)) - Math.round(last);
  if(running && delta > 0 && now - last < 5000) elapsed = Math.min(limit,elapsed + delta);
  last = now;
}
function activity(){
  tick();
  until = !document.hidden && document.hasFocus() ? last + 60000 : 0;
}
for(const event of ["focus","pageshow","pointerdown","pointermove","keydown","wheel"])
  window.addEventListener(event,activity);
function pause(){
  tick(); until = 0;
  if(running) persist();
}
window.addEventListener("blur",pause);
window.addEventListener("pagehide",pause);
document.addEventListener("visibilitychange",() => document.hidden ? pause() : activity());
setInterval(() => {
  if(!running) return;
  tick();
  if(last < until) persist();
},1000);

function choose(choice){
  if(!running || conflict) return;
  tick();
  running = false;
  answers.push({id:trials[answers.length].id,choice,ms:elapsed});
  elapsed = 0;
  persist();
  showBreak();
}
async function start(){
  if(conflict || finished() || el("start").disabled) return;
  el("start").disabled = el("load").disabled = true;
  el("message").textContent = "Loading…";
  const trial = trials[answers.length];
  const images = trial.images.map(raw => {
    const image = new Image();
    image.src = "data:image/png;base64," + raw;
    return image;
  });
  try{await Promise.all(images.map(image => image.decode()));}
  catch{
    el("message").textContent = "Could not load the map. Reopen the original file.";
    return;
  }
  el("message").textContent = "";
  el("load").disabled = false;
  el("break").hidden = true;
  el("trial").hidden = false;
  el("step").textContent = "Question " + (answers.length + 1) + " of " + trials.length;
  el("task").textContent = trial.task;
  el("question").textContent = paired ? "Which map would you use for this task?" : "Choose your answer";
  el("hint").textContent = (paired ? "Zoom both maps together. " : "") +
    "When enlarged, drag the map or focus it and use arrow keys. Each choice is final.";
  el("maps").classList.toggle("pair",paired);
  images.forEach(mount);
  zoom(1);
  for(const [value,label] of options(trial)){
    const button = document.createElement("button");
    button.textContent = label;
    button.onclick = () => choose(value);
    el("answers").append(button);
  }
  window.scrollTo(0,0);
  el("task").focus({preventScroll:true});
  activity();
  running = true;
}
el("start").onclick = start;
el("load").onclick = () => el("file").click();
el("file").onchange = async event => {
  const file = event.target.files[0];
  event.target.value = "";
  if(!file || running || el("load").disabled || conflict) return;
  el("start").disabled = el("load").disabled = true;
  el("message").textContent = "";
  try{
    if(file.size > 1000000) throw new Error("Too large");
    const incoming = checked(JSON.parse(await file.text()));
    if(!answers.every((a,i) => incoming[i]?.id === a.id && incoming[i].choice === a.choice && incoming[i].ms === a.ms))
      throw new Error("Would change a locked answer");
    if(needsRestore && !incoming.length) throw new Error("Missing saved answers");
    if(needsRestore){
      needsRestore = false;
      el("error").textContent = "";
    }
    if(incoming.length > answers.length) elapsed = 0;
    answers = incoming;
    persist();
    showBreak();
    el("message").textContent = "Responses loaded.";
  }catch{
    el("message").textContent = "Cannot load this file. Use a copy from this study that preserves every saved answer.";
  }finally{
    el("start").disabled = conflict || needsRestore;
    el("load").disabled = conflict;
  }
};
el("save").onclick = () => {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(response(),null,2)],{type:"application/json"}));
  a.download = "study-responses-" + study.slice(0,12) + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href),30000);
  el("message").textContent = "Check your downloads for " + a.download + ".";
};
async function initialize(){
  el("save").hidden = el("load").disabled = true;
  try{
    const hash = await crypto.subtle.digest("SHA-256",new TextEncoder().encode(payload));
    packetDigest = Array.from(new Uint8Array(hash),b => b.toString(16).padStart(2,"0")).join("");
  }catch{
    el("error").textContent = "This browser cannot identify the local map packet. Open the original file in a current desktop browser.";
    return;
  }
  el("progress").max = trials.length;
  el("load").disabled = false;
  resume();
  showBreak();
}
initialize();
</script>
</html>"""
