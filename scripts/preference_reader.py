"""Self-contained feedback page. Only the blinded packet belongs in this file."""
import json


def html(packet):
    encoded = json.dumps(packet, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return _PAGE.replace("__PACKET__", encoded.replace("<", r"\u003c"))


_PAGE = r"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">
<title>Map comparison · Reader feedback</title>
<style>
*{box-sizing:border-box}
:root{--ink:#173c39;--line:#c8d2cc;--paper:#fbfaf6;--wash:#e6eeea;--accent:#136658}
body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.4 system-ui,sans-serif}
header,nav,.row,.tools,.label,.actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
header{padding:12px 2vw;justify-content:space-between;border-bottom:1px solid var(--line)}
header strong{font:600 20px Georgia,serif}
small,.tip,#status,#message{font-size:13px;color:#455e59}
header small{border-left:1px solid var(--line);padding-left:12px;margin-left:4px}
button,select,textarea,input{font:inherit;color:inherit}
button,select,textarea,.choice{background:white;border:1px solid #aabbb4;border-radius:5px;padding:8px 12px}
button,select,.choice{cursor:pointer;font-size:14px;font-weight:550}
button:enabled:hover,select:hover,.choice:has(input:enabled):hover{background:var(--wash);color:var(--ink)}
button:disabled{opacity:.45;cursor:default}
:focus-visible{outline:3px solid #b4551f;outline-offset:2px}
.primary{background:var(--ink);color:white;border-color:var(--ink)}
main{display:grid;grid-template-columns:minmax(0,1fr) clamp(300px,25vw,400px);min-height:calc(100dvh - 63px)}
section{background:#e8ebe5;padding:12px 1.4vw;min-width:0}
.tools,nav{justify-content:space-between}
.tools button{min-width:38px}
#sheet,#zoom{font-size:14px;font-weight:600;font-variant-numeric:tabular-nums;text-align:center;min-width:50px}
.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1.5vw}
.label{font-size:13px;letter-spacing:.12em;text-transform:uppercase;justify-content:center;margin:10px 0 7px;font-weight:700}
.frame{height:max(360px,calc(100dvh - 210px));position:relative;overflow:hidden;user-select:none}
img{max-width:100%;max-height:100%;position:absolute;left:50%;top:50%;pointer-events:none}
.magnified .frame{cursor:grab;touch-action:none}
.magnified .frame:active{cursor:grabbing}
.tip{text-align:center;margin:10px 0 0}
aside{padding:20px clamp(18px,1.7vw,32px);border-left:1px solid var(--line);overflow-wrap:anywhere}
nav select{padding:7px 4px;max-width:100%}
nav button{padding:7px 10px}
#progress{font-size:13px;margin-top:9px}
progress{width:100%;height:6px;accent-color:var(--accent);display:block;margin:6px 0 22px}
.cap{font-size:12px;text-transform:uppercase;letter-spacing:.1em;color:var(--accent);font-weight:700}
h1{font:normal clamp(23px,2vw,32px)/1.14 Georgia,serif;margin:6px 0 18px}
fieldset{border:0;padding:0;margin:0;min-width:0}
legend{padding:0;font-weight:650;text-wrap:balance}
#instruction{margin:5px 0 10px;font-size:14px}
fieldset small{display:block;margin-bottom:10px}
.choices{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px}
.choice{display:flex;gap:7px;align-items:center;padding:9px 10px}
.choice:last-child{grid-column:1/-1}
.choice:has(input:disabled){color:#61706d;cursor:default;background:transparent}
.choice:has(:checked){border-color:var(--accent);background:#dcece4;box-shadow:inset 0 0 0 1px var(--accent)}
input{margin:0;accent-color:var(--accent);height:17px;width:17px;flex:none}
.reason{display:block;margin:17px 0 6px;font-size:14px;font-weight:600}
textarea{width:100%;display:block;resize:vertical;font-size:16px}
.actions{justify-content:space-between;margin:12px 0}
#message{color:var(--accent)}
#status{border-top:1px solid var(--line);padding-top:12px}
#reset{display:block;margin-top:12px;background:transparent}
#notice:not(:empty){padding:8px 2vw;background:var(--wash);font-size:14px;font-weight:600}
@media(min-width:901px) and (max-height:850px){
 aside{padding-block:12px}h1,progress{margin-bottom:12px}
 .reason{margin-top:10px}#status{margin:8px 0;padding-top:8px}
}
@media(max-width:900px){
 main{display:block}aside{border:0;padding:16px}
 .frame{height:clamp(218px,67vw,62dvh)}
 section{padding:10px}header{padding:10px 14px}
 progress{margin-bottom:14px}
}
@media(max-width:490px){
 .tools .row{gap:4px}.tools button{min-width:30px;padding:8px}
 #sheet,#zoom{font-size:13px;min-width:38px}.tip{font-size:12px}
}
</style>
<header>
  <div class="row"><strong>Map comparison</strong><small>Feedback only</small></div>
  <div class="row">
    <input type="file" id="file" accept=".json,application/json" hidden>
    <button id="restore">Load responses</button>
    <button id="save" class="primary">Save responses</button>
  </div>
</header>
<div id="notice" role="status"></div>
<main>
<section aria-label="Map sheets">
  <div class="tools">
    <div class="row">
      <button id="back" aria-label="Previous sheet">←</button>
      <span id="sheet" aria-live="polite"></span>
      <button id="forward" aria-label="Next sheet">→</button>
    </div>
    <div class="row">
      <button id="less" aria-label="Zoom out">−</button><span id="zoom"></span>
      <button id="more" aria-label="Zoom in">+</button><button id="fit">Fit</button>
    </div>
  </div>
  <div class="pair" id="pair">
    <div><div class="label">Map A</div><div class="frame" tabindex="0" aria-label="Pan both maps from A" role="group">
      <img id="left" alt="Map A" draggable="false" aria-describedby="left-description">
      <span id="left-description" hidden></span></div></div>
    <div><div class="label">Map B</div><div class="frame" tabindex="0" aria-label="Pan both maps from B" role="group">
      <img id="right" alt="Map B" draggable="false" aria-describedby="right-description">
      <span id="right-description" hidden></span></div></div>
  </div>
  <p class="tip">Zoom both maps together. Drag either map or focus it and use the arrow keys.</p>
</section>
<aside>
  <nav aria-label="Comparison">
    <select id="jump" aria-label="Choose pair"></select>
    <div class="row"><button id="prev">Back</button><button id="next">Next</button></div>
  </nav>
  <div id="progress" aria-live="polite"></div><progress id="meter" aria-label="Answered"></progress>
  <div id="audience" class="cap"></div><h1 id="task"></h1>
  <fieldset id="decision" disabled>
    <legend>Which map works better for this task?</legend>
    <p id="instruction" role="status"></p>
    <small>Results require an answer for every pair. Choose Unsure if undecided.</small>
    <div class="choices">
      <label class="choice"><input type="radio" name="vote" value="left">Map A</label>
      <label class="choice"><input type="radio" name="vote" value="right">Map B</label>
      <label class="choice"><input type="radio" name="vote" value="tie">Both equally</label>
      <label class="choice"><input type="radio" name="vote" value="neither">Neither</label>
      <label class="choice"><input type="radio" name="vote" value="unsure">Unsure</label>
    </div>
  </fieldset>
  <label class="reason" for="note">What stood out? <small>Optional</small></label>
  <textarea id="note" rows="3" maxlength="1000"></textarea>
  <div class="actions"><button id="clear">Clear choice</button><button id="continue" class="primary">Next pair →</button></div>
  <p id="message" role="status"></p><p id="status"></p>
  <small>This records your preference and active time per pair. It does not approve a map or send your responses anywhere.</small>
  <button id="reset">Clear all responses</button>
</aside>
</main>
<noscript>Open this file in a browser with JavaScript enabled to compare maps.</noscript>
<script id="packet" type="application/json">__PACKET__</script>
<script>
"use strict";
const el = id => document.getElementById(id);
const {version, study, pairs} = JSON.parse(el("packet").textContent);
const key = version + ":" + study;
const choices = [...document.querySelectorAll('input[name="vote"]')];
const images = [el("left"), el("right")];
const limit = 86400000;
const blank = () => pairs.map(({id}) => ({id, choice:null, note:"", active_ms:0, pages:[]}));
let responses = blank();
let pos = 0, sheet = 0, generation = 0, loaded = false, ready = false;
let persist = true, lastSaved = null, cleared = false;
const current = () => responses[pos];
const pages = () => pairs[pos].left.length;
const packet = () => ({version, study, responses});

function valid(row, i) {
  if (!row || row.id !== pairs[i].id || Object.keys(row).length !== 5) return false;
  const count = pairs[i].left.length;
  return (row.choice === null || choices.some(c => c.value === row.choice))
    && typeof row.note === "string" && [...row.note].length <= 1000 && !/[\ud800-\udfff]/u.test(row.note)
    && Number.isInteger(row.active_ms) && row.active_ms >= 0 && row.active_ms <= limit
    && Array.isArray(row.pages) && row.pages.length === new Set(row.pages).size
    && row.pages.every(n => Number.isInteger(n) && n >= 1 && n <= count)
    && (row.choice === null || row.pages.length === count);
}
function checked(data) {
  if (!data || data.version !== version || data.study !== study || Object.keys(data).length !== 3 ||
      !Array.isArray(data.responses) || data.responses.length !== pairs.length || !data.responses.every(valid)) {
    throw new Error("Mismatched response file");
  }
  return data.responses;
}
function unchanged() {
  if (localStorage.getItem(key) === lastSaved) return true;
  persist = false;
  el("reset").disabled = true;
  el("notice").textContent = "Another tab changed the saved copy. Save responses before reloading.";
  return false;
}
function save() {
  if (cleared) return;
  if (persist) {
    try {
      if (unchanged()) {
        const value = JSON.stringify({pos, sheet, data:packet()});
        localStorage.setItem(key, value);
        lastSaved = value;
      }
    }
    catch { persist = false; }
  }
  el("status").textContent = persist ? "Progress saved in this browser. Download a copy before closing."
    : "Progress only lasts in this tab. Save responses before closing.";
}
function resume() {
  try {
    lastSaved = localStorage.getItem(key);
    if (lastSaved === null) return;
    const value = JSON.parse(lastSaved);
    responses = checked(value.data);
    const done = responses.filter(row => row.choice).length;
    el("notice").textContent = `Resumed saved responses from this browser with ${done} of ${pairs.length} answered.`;
    if (Number.isInteger(value.pos) && pairs[value.pos]) pos = value.pos;
    if (Number.isInteger(value.sheet) && value.sheet >= 0 && value.sheet < pages()) sheet = value.sheet;
  } catch { persist = false; }
}

let scale = 1, x = 0, y = 0, drag;
function move(dx=0, dy=0) {
  const map = images[0], frame = map.parentElement;
  const size = getComputedStyle(map);
  const height = Number.parseFloat(size.height) * scale;
  const {left, right} = pairs[pos].views;
  // At fit, center each sheet. When enlarged, align map frames around
  // their midpoint and allow enough extra travel to see both full margins.
  const shift = scale === 1 ? 0 : (right[sheet].top - left[sheet].top) * height / 2;
  const clamp = (v, range) => Math.sign(v) * Math.min(Math.abs(v), Math.max(0,range / 2));
  x = scale === 1 ? 0 : clamp(x + dx, Number.parseFloat(size.width) * scale - frame.clientWidth);
  y = scale === 1 ? 0 : clamp(y + dy, height + 2 * Math.abs(shift) - frame.clientHeight);
  for (const image of images) {
    const offset = image === map ? shift : -shift;
    image.style.transform = `translate(-50%,-50%) translate(${x}px,${y+offset}px) scale(${scale})`;
  }
}
function zoom(value) {
  const previous = scale;
  scale = Math.max(1, Math.min(8, value));
  x *= scale / previous;
  y *= scale / previous;
  move();
  el("pair").classList.toggle("magnified", scale > 1);
  el("zoom").textContent = Math.round(scale*100) + "%";
  el("less").disabled = el("fit").disabled = scale === 1;
  el("more").disabled = scale === 8;
}
el("less").onclick = () => zoom(scale/1.5);
el("more").onclick = () => zoom(scale*1.5);
el("fit").onclick = () => zoom(1);
window.addEventListener("resize", () => move());
for (const frame of document.querySelectorAll(".frame")) {
  frame.onpointerdown = e => {
    if (scale === 1 || !e.isPrimary || e.button !== 0) return;
    frame.setPointerCapture(e.pointerId);
    drag = e;
  };
  frame.onpointermove = e => {
    if (!drag || e.pointerId !== drag.pointerId) return;
    move(e.clientX - drag.clientX, e.clientY - drag.clientY);
    drag = e;
  };
  frame.onlostpointercapture = () => { drag = null; };
  frame.onkeydown = e => {
    const delta = {ArrowUp:[0,40],ArrowDown:[0,-40],ArrowLeft:[40,0],ArrowRight:[-40,0]}[e.key];
    if (delta) { e.preventDefault(); move(...delta); }
  };
}

let last = performance.now(), activeUntil = 0;
function tick() {
  const now = performance.now();
  const ms = Math.round(Math.min(now,activeUntil)) - Math.round(last);
  if (ready && !cleared && ms > 0 && now-last < 5000)
    current().active_ms = Math.min(limit, current().active_ms + ms);
  last = now;
}
function activity() {
  tick();
  activeUntil = document.hidden || !document.hasFocus() ? 0 : last + 60000;
  if (loaded && !ready && activeUntil) markSeen();
}
for (const name of ["pointerdown","pointermove","keydown","wheel","focus","blur","pageshow"])
  window.addEventListener(name, activity);
document.addEventListener("visibilitychange", () => {
  activity();
  if (document.hidden) save();
});
window.addEventListener("pagehide", () => { tick(); save(); });
setInterval(() => { tick(); if (ready && last < activeUntil) save(); }, 1000);

function progress() {
  const done = responses.filter(row => row.choice).length;
  el("progress").textContent = `${done} of ${pairs.length} answered`;
  el("meter").value = done;
  responses.forEach((r,i) => {
    el("jump").options[i].text = `Pair ${i+1}${r.choice ? " ✓" : ""}`;
  });
  for (const c of choices) c.checked = c.value === current().choice;
  el("clear").disabled = !current().choice;
  el("continue").textContent = done === pairs.length ? "Save responses" : "Next open pair →";
  el("continue").disabled = !current().choice;
}
function markSeen() {
  ready = true;
  if (!current().pages.includes(sheet+1)) current().pages.push(sheet+1);
  el("decision").disabled = current().pages.length !== pages();
  el("instruction").textContent = el("decision").disabled ? "Check each sheet before choosing." : "Choose one answer for this pair.";
  save();
}
async function showPage(number) {
  tick();
  loaded = ready = false;
  sheet = number;
  const token = ++generation;
  el("back").disabled = sheet === 0;
  el("forward").disabled = sheet === pages()-1;
  el("sheet").textContent = `Sheet ${sheet+1} of ${pages()}`;
  el("decision").disabled = true;
  el("instruction").textContent = "Loading sheets…";
  el("pair").style.visibility = "hidden";
  for (const image of images) {
    image.src = "data:image/png;base64," + pairs[pos][image.id][sheet];
    image.alt = `Map ${image === images[0] ? "A" : "B"}, sheet ${sheet+1}`;
    el(image.getAttribute("aria-describedby")).textContent = pairs[pos].views[image.id][sheet].description;
  }
  try { await Promise.all(images.map(image => image.decode())); }
  catch {
    if (token === generation) el("instruction").textContent = "Could not load both maps. Reopen the original file.";
    return;
  }
  if (token !== generation) return;
  zoom(1);
  el("pair").style.visibility = "";
  loaded = true;
  activity();
}
function openPair(index, number=0) {
  tick();
  pos = index;
  el("jump").selectedIndex = pos;
  el("prev").disabled = pos === 0;
  el("next").disabled = pos === pairs.length-1;
  el("audience").textContent = "For " + pairs[pos].audience;
  el("task").textContent = pairs[pos].task;
  el("note").value = current().note;
  el("message").textContent = "";
  progress();
  showPage(number);
}
for (const c of choices) c.onchange = () => { current().choice = c.value; progress(); save(); };
el("clear").onclick = () => { current().choice = null; progress(); save(); };
el("reset").onclick = () => {
  if (!confirm("Clear all answers, notes and times for this comparison in this browser? Downloaded files will remain.")) return;
  try {
    if (!unchanged()) return;
    localStorage.removeItem(key);
    lastSaved = null;
    persist = true;
  } catch {
    if (lastSaved !== null) {
      el("notice").textContent = "Could not clear the saved copy. Your answers are unchanged.";
      return;
    }
    persist = false;
  }
  cleared = true;
  loaded = ready = false;
  responses = blank();
  openPair(0);
  el("notice").textContent = "Responses cleared. You can close this tab or begin again.";
  el("status").textContent = "Progress will resume with your next action.";
  window.scrollTo(0,0);
};
// Closing the tab after clearing must leave no saved record.
for (const name of ["click", "input"]) document.querySelector("main").addEventListener(name, () => {
  if (cleared) {
    tick();
    cleared = false;
    el("notice").textContent = "";
    save();
  }
}, true);
el("note").oninput = e => { current().note = e.target.value; save(); };
el("prev").onclick = () => openPair(pos-1);
el("next").onclick = () => openPair(pos+1);
el("jump").onchange = e => openPair(e.target.selectedIndex);
el("back").onclick = () => showPage(sheet-1);
el("forward").onclick = () => showPage(sheet+1);
function nextOpen() {
  const next = responses.findIndex((r,i) => i > pos && !r.choice);
  return next < 0 ? responses.findIndex(r => !r.choice) : next;
}
el("continue").onclick = () => {
  const index = nextOpen();
  if (index < 0) el("save").click();
  else { openPair(index); window.scrollTo(0,0); }
};
el("restore").onclick = () => el("file").click();
el("file").onchange = async e => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  try {
    const incoming = checked(JSON.parse(await file.text()));
    const started = responses.some(r => r.choice || r.note || r.active_ms || r.pages.length);
    if (started && !confirm("Replace your current answers, notes, sheet visits and times with this saved copy?")) return;
    // Stop the old sheet's clock before openPair ticks against the restored rows.
    loaded = ready = false;
    responses = incoming;
    cleared = false;
    if (!el("reset").disabled) el("notice").textContent = "";
    openPair(Math.max(0,responses.findIndex(r => !r.choice)));
    el("message").textContent = "Saved responses loaded.";
  } catch { el("message").textContent = "Could not load responses. Use a saved copy from this comparison."; }
};
el("save").onclick = () => {
  tick();
  save();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(packet(),null,2)],{type:"application/json"}));
  a.download = "preference-responses.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
  el("message").textContent = "Check your downloads for preference-responses.json.";
};
el("meter").max = pairs.length;
pairs.forEach(() => el("jump").add(new Option()));
resume();
openPair(pos, sheet);
</script>
</html>"""
