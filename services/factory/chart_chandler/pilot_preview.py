"""Offline read-only rehearsal, rendered exclusively from the public deck."""
from base64 import b64encode
from hashlib import sha256
from html import escape
import re
from string import Template


# Keep the original chrome solely for byte-for-byte replay of sealed decks.
_LEGACY = dict(paper="#faf9f3", ink="#143b36", accent="rust", emphasis="#963e21", rule="#bcc8bf",
               body='"Avenir Next",system-ui,sans-serif', heading="Georgia,serif", hover="#e0eae4",
               mat="#e2e8df", wordmark="h1 span{color:#52726b}")
_NEUTRAL = dict(paper="#ffffff", ink="#20262f", accent="accent", emphasis="#354d70", rule="#b7c0cc",
                body="system-ui,sans-serif", heading="system-ui,sans-serif", hover="#e3e8ef",
                mat="#edf0f4", wordmark="")

_STYLE = Template("""
*{box-sizing:border-box}
:root{--paper:$paper;--ink:$ink;--$accent:$emphasis;--rule:$rule;
  font:16px/1.5 $body;background:var(--paper);color:var(--ink)}
body{max-width:1610px;margin:auto;padding:0 clamp(14px,3vw,54px) 32px;overflow-wrap:anywhere}
h1,h2,p,figure,ol{margin:0}
header,nav,.line,.switch,.sequence{display:flex;align-items:center;gap:10px}
header,nav,.line{justify-content:space-between;flex-wrap:wrap}
header{border-bottom:2px solid var(--ink);padding:18px 0}
h1{font:normal clamp(1.3rem,2.1vw,2rem)/1.15 $heading;letter-spacing:-.035em}
$wordmark
small,.caption,header strong{display:block;font:bold .74rem/1.5 $body;
  letter-spacing:.13em;text-transform:uppercase}
header strong,small{color:var(--$accent)}
header p,.hint{font-size:.9rem}
nav{padding:14px 0}
button,a{color:inherit;font:inherit;cursor:pointer;font-size:.92rem;font-weight:650}
button{border:1px solid var(--rule);border-radius:3px;padding:7px 12px;background:transparent;min-height:40px}
button:hover:not(:disabled),.link:hover{background:$hover}
button:disabled{opacity:.45;cursor:default}
:focus-visible{outline:3px solid var(--$accent);outline-offset:3px}
.sequence{gap:5px;flex-wrap:wrap}
.sequence button{min-width:39px;padding:6px;border:0;font-variant-numeric:tabular-nums}
button[aria-current],button[aria-current]:hover:not(:disabled){background:var(--ink);color:white}
article{display:grid;grid-template-columns:minmax(0,1.65fr) minmax(320px,1fr);gap:0 clamp(24px,4vw,66px);
  grid-template-areas:"map question" "map detail";grid-template-rows:auto 1fr}
.question{grid-area:question;border-top:1px solid var(--rule);padding-top:20px}
h2{font:normal clamp(1.75rem,2.6vw,2.85rem)/1.12 $heading;letter-spacing:-.025em;margin:12px 0 22px}
.detail{grid-area:detail}
ol{padding:0;list-style-position:inside;margin:6px 0 24px}
li{border-bottom:1px solid var(--rule);padding:10px 0;font-size:1.08rem}
li::marker{font-weight:bold;color:var(--$accent)}
.detail p{margin:6px 0 20px}
.map{grid-area:map;align-self:start;background:$mat}
.line{padding:8px 13px;font-size:.9rem}
.sheet{gap:4px;flex-wrap:wrap}
.sheet button{border:0}
.sheet button:hover:not(:disabled):not([aria-current]){background:var(--paper)}
figure a{display:block;padding:0 14px}
img{display:block;width:100%;height:clamp(410px,calc(100svh - 283px),1060px);object-fit:contain}
.link{text-underline-offset:3px;padding:5px}
footer{border-top:1px solid var(--rule);margin-top:22px;padding-top:12px}
.hidden{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
[hidden]{display:none}
@media(min-width:931px){header div{text-align:right}}
@media(max-width:930px){
  article{display:flex;flex-direction:column}
  .sequence{display:none}
  nav{gap:4px}
  .line{padding:6px 9px}
  .question{padding-top:12px}
  h2{font-size:clamp(1.4rem,4.3vw,2rem);margin:8px 0 14px}
  .detail{margin-top:20px}
  img{height:auto;max-height:80svh}
  figure a{padding:0 8px}
}
@media(max-width:410px){.switch{gap:2px}button{padding:5px 9px}.line{gap:4px}}
""")

_PRACTICE_STYLE = """
#lesson,.answer{background:#eef3fa;border-left:3px solid var(--accent);padding:12px 16px;font-size:.94rem}
#lesson:not([hidden]){display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:16px}
#lesson p{flex:1 1 300px}
#lesson strong{display:block}
#lesson button{background:white;border-color:var(--accent)}
#lesson button:hover{background:#e3e8ef}
.answer{margin:0 0 20px}
.answer summary{cursor:pointer;font-weight:650;color:#243f68}
.answer .explanation{margin:10px 0 4px}
.answer[open] .closed,.answer:not([open]) .opened{display:none}
#next.begin{background:var(--ink);color:white}
#next.begin:hover{background:var(--accent)}
@media(min-width:931px){
  #lesson:not([hidden]) + main img{height:clamp(390px,calc(100svh - 385px),960px)}
}
"""

_START = """
const tasks = [...document.querySelectorAll("article")];
const bar = document.querySelector("nav");
const jumps = [...bar.querySelectorAll(".sequence button")];
const back = bar.querySelector("#prev"), next = bar.querySelector("#next");
let current = 0;
function mark(buttons,index){
  buttons.forEach((b,i)=>i===index ? b.setAttribute("aria-current","step") : b.removeAttribute("aria-current"));
}
"""

_ORIGINAL_NAV = """function show(index){
  if(index<0 || index>=tasks.length) return;
  current = index;
  tasks.forEach((task,i)=>task.hidden=i!==index);
  mark(jumps,index);
  back.disabled = index===0;
  next.disabled = index===tasks.length-1;
  bar.querySelector("#count").textContent = "Task " + (index+1) + " of " + tasks.length;
}
"""

_PRACTICE_NAV = """const lesson = document.querySelector("#lesson");
const skip = document.querySelector("#skip");
const examples = tasks.filter(task=>task.classList.contains("practice")).length;
let started = false;
function show(index){
  if(index<0 || index>=tasks.length || (started && index<examples)) return;
  current = index;
  const practice = index<examples, lastExample = index===examples-1;
  const step = practice ? index : index-examples;
  const count = practice ? examples : tasks.length-examples;
  const label = practice ? "Practice" : "Task";
  started = !practice;
  lesson.hidden = started;
  skip.hidden = lastExample;
  tasks.forEach((task,i)=>{
    task.hidden=i!==index;
    if(task.hidden) task.querySelector("details")?.removeAttribute("open");
  });
  jumps.forEach((button,i)=>{
    button.hidden = i>=count;
    button.setAttribute("aria-label",label+" "+(i+1));
    button.onclick = ()=>move(practice ? i : examples+i);
  });
  mark(jumps,step);
  back.disabled = step===0;
  next.disabled = index===tasks.length-1;
  next.classList.toggle("begin",lastExample);
  next.textContent = lastExample ? "Begin tasks →" : "Next →";
  if(lastExample) next.removeAttribute("aria-keyshortcuts");
  else next.setAttribute("aria-keyshortcuts","ArrowRight");
  bar.querySelector("#count").textContent = label+" "+(step+1)+" of "+count;
}
skip.onclick = ()=>move(examples);
function changeStep(index){
  if(started && index<examples) return;
  if(!started && index>=examples) return;
  move(index);
}
"""

_NAVIGATION = """function move(index){
  if(index<0 || index>=tasks.length) return;
  show(index);
  tasks[index].querySelector("h2").focus({preventScroll:true});
  window.scrollTo(0,0);
}
tasks.forEach(task=>{
  const buttons = [...task.querySelectorAll(".sheet button")];
  const pages = [...task.querySelectorAll("figure")];
  function openSheet(index){
    pages.forEach((p,i)=>p.hidden=i!==index);
    mark(buttons,index);
    task.querySelector(".hidden").textContent = "Showing sheet " + (index+1) + " of " + pages.length;
  }
  buttons.forEach((b,i)=>b.onclick=()=>openSheet(i));
  task.querySelector(".sheet").hidden=false;
  openSheet(0);
});
"""

_ORIGINAL_JUMPS = """jumps.forEach((b,i)=>b.onclick=()=>move(i));
"""

_CONTROLS = Template("""back.onclick=()=>move(current-1);
next.onclick=()=>move(current+1);
document.addEventListener("keydown",event=>{
  if(event.altKey||event.ctrlKey||event.metaKey||event.shiftKey) return;
  if(event.key==="ArrowLeft" || event.key==="ArrowRight"){
    event.preventDefault();
    ${step}(current+(event.key==="ArrowRight" ? 1 : -1));
  }
});
bar.hidden=false;
show(0);
""")


def _text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected nonempty rehearsal text")
    return escape(value)


def _task(item, index, *, practice=False):
    fields = {"code", "task", "audience", "question", "choices", "sheets", "scale"}
    if practice:
        fields.add("solution")
    if not isinstance(item, dict) or set(item) != fields:
        raise ValueError("Only public rehearsal fields are permitted")
    choices, sheets = item["choices"], item["sheets"]
    if (type(item["scale"]) is not int or item["scale"] < 1
            or not isinstance(choices, list) or len(choices) != 4
            or not isinstance(sheets, list) or not 1 <= len(sheets) <= 3):
        raise ValueError("Invalid rehearsal choices, scale or sheet count")
    label = "Practice" if practice else "Task"
    key = f"practice-{index}" if practice else index
    controls, pages = [], []
    for number, src in enumerate(sheets, 1):
        if not isinstance(src, str) or not re.fullmatch(r"maps/[A-Za-z0-9_-]+\.png", src):
            raise ValueError("Expected a local map sheet")
        title = f"Sheet {number} of {len(sheets)}"
        controls.append(f'<button aria-controls="page-{key}-{number}">Sheet {number}</button>')
        pages.append(f"""<figure id="page-{key}-{number}">
<a href="{src}" target="_blank" rel="noopener" aria-label="Open {title} at full size in a new tab">
<img src="{src}" loading="lazy" alt="{label} {index} · {title} · synthetic map"></a>
<figcaption class="line">Print scale 1:{item['scale']:,}
<a class="link" href="{src}" target="_blank" rel="noopener">Full size ↗</a></figcaption></figure>""")
    options = "".join(f"<li>{_text(choice)}</li>" for choice in choices)
    annotation = ""
    kind = ""
    if practice:
        kind = ' class="practice"'
        annotation = f"""<details class="answer">
<summary><span class="closed">Show worked answer</span><span class="opened">Hide worked answer</span></summary>
<div class="explanation">{_text(item['solution'])}</div></details>
"""
    return f"""<article{kind} aria-labelledby="question-{key}">
<div class="question"><small>{label} {index:02} · {_text(item['code'])}</small>
<h2 id="question-{key}" tabindex="-1">{_text(item['question'])}</h2></div>
<div class="map">
<div class="line"><div class="switch sheet" hidden>{''.join(controls)}</div>
<span class="hidden" role="status"></span></div>
{''.join(pages)}</div>
<div class="detail">
<div class="caption">Answer choices</div><ol type="A">{options}</ol>
{annotation}<div class="caption">Map purpose</div><p>{_text(item['task'])}</p>
<div class="caption">Audience</div><p>{_text(item['audience'])}</p></div></article>"""


# Explicit leakage guard for the current arms and production tools. A separate
# artifact audit is still required for the lettering on the map sheets.
_CUE = re.compile(
    r"\b(?:press|pypdf|pdfminer|pdfium|pdftoppm|poppler|compositor|(?:survey|atlas) preparation|(?:diamond|round)[\W_]+(?:symbols|stops)|(?:alternative|standard)[\W_]+(?:inks|palette))\b|"
    r"chart[\W_]*chandler|qgis|pymupdf|reportlab|maplibre|deterministic|single[\W_]*agent|"
    r"specialized[\W_]*(?:no|with)[\W_]*critic|professional[\W_]*reference|"
    r"\b(?:folio|frieze)\b|operator/|atlas-(?:ink|heath|survey)-v1|spec_sha256|candidate_hash|sim-\d+",
    re.IGNORECASE,
)


def has_producer_cue(text):
    return bool(_CUE.search(text))


def _check_mask(items):
    codes = set()
    for item in items:
        code = item["code"]
        if not re.fullmatch(r"[a-f0-9]{16}", code) or code in codes:
            raise ValueError("Expected distinct opaque task codes")
        codes.add(code)
        for index, sheet in enumerate(item["sheets"], 1):
            if sheet != f"maps/{code}-{index:02}.png":
                raise ValueError("Unexpected sheet identity for masked task")
        for text in (item["question"], item["task"], item["audience"], *item["choices"], item.get("solution", "")):
            if has_producer_cue(text) or re.search(
                    r"\b(?:field|classic|transit|alpine)\s+(?:edition|treatment|style)\b", text, re.I):
                raise ValueError("Production cue in masked task")


def html(deck: dict) -> str:
    """Only worked examples may carry solutions. No viewer records responses."""
    guided = isinstance(deck, dict) and deck.get("version") in ("s13-deck-3", "s13-deck-4", "s13-deck-5", "s13-deck-6")
    fields = {"version", "items", "practice"} if guided else {"version", "items"}
    if (not isinstance(deck, dict) or set(deck) != fields
            or deck["version"] not in ("s13-deck-1", "s13-deck-2", "s13-deck-3", "s13-deck-4", "s13-deck-5", "s13-deck-6")
            or not isinstance(deck["items"], list) or len(deck["items"]) != 12):
        raise ValueError("Expected twelve public S13 tasks")
    tasks = "".join(_task(item, i) for i, item in enumerate(deck["items"], 1))
    masked = deck["version"] != "s13-deck-1"
    practice = deck.get("practice", [])
    lesson = ""
    if guided:
        if not isinstance(practice, list) or len(practice) != 4:
            raise ValueError("Expected four practice tasks")
        tasks = "".join(_task(item, i, practice=True) for i, item in enumerate(practice, 1)) + tasks
        lesson = """<aside id="lesson" aria-label="Practice instructions">
<p><strong>Four unscored examples</strong>Use the map and legend to choose an answer in your head.
Reveal the explanation below the choices. The 12 main tasks have no hints.</p>
<button id="skip" hidden>Skip practice →</button></aside>
"""
    if masked:
        _check_mask(practice + deck["items"])
    title = "Map reading" if masked else "ChartChandler <span>/ Map reading</span>"
    style = _STYLE.substitute(_NEUTRAL if masked else _LEGACY)
    jumps = "".join(f'<button aria-label="Task {i}">{i:02}</button>' for i in range(1, 13))
    if guided:
        style += _PRACTICE_STYLE
        script = _START + _PRACTICE_NAV + _NAVIGATION + _CONTROLS.substitute(step="changeStep")
    else:
        script = _START + _ORIGINAL_NAV + _NAVIGATION + _ORIGINAL_JUMPS + _CONTROLS.substitute(step="move")
    policy = b64encode(sha256(script.encode()).digest()).decode()
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src file:;
 style-src 'unsafe-inline'; script-src 'sha256-{policy}'; base-uri 'none'; form-action 'none'">
<title>Map reading · Synthetic rehearsal</title>
<style>{style}</style></head>
<body><header><h1>{title}</h1>
<div><strong>Synthetic rehearsal</strong><p>No participants. No responses collected.</p></div></header>
<nav aria-label="Reading tasks" hidden>
<div class="caption" id="count" aria-live="polite"></div>
<div class="sequence">{jumps}</div>
<div class="switch"><button id="prev" aria-keyshortcuts="ArrowLeft">← Previous</button>
<button id="next" aria-keyshortcuts="ArrowRight">Next →</button></div></nav>
{lesson}<main>{tasks}</main>
<footer class="hint"><noscript>All tasks and sheets are shown. </noscript>
Use the left and right arrow keys to change tasks. Open a sheet in a new tab for full resolution.
Fictional geography. Do not use for navigation.</footer>
<script>{script}</script></body></html>
"""
