"""Offline read-only rehearsal, rendered exclusively from the public deck."""
from base64 import b64encode
from hashlib import sha256
from html import escape
import re


_STYLE = """
*{box-sizing:border-box}
:root{--paper:#faf9f3;--ink:#143b36;--rust:#963e21;--rule:#bcc8bf;
  font:16px/1.5 "Avenir Next",system-ui,sans-serif;background:var(--paper);color:var(--ink)}
body{max-width:1610px;margin:auto;padding:0 clamp(14px,3vw,54px) 32px;overflow-wrap:anywhere}
h1,h2,p,figure,ol{margin:0}
header,nav,.line,.switch,.sequence{display:flex;align-items:center;gap:10px}
header,nav,.line{justify-content:space-between;flex-wrap:wrap}
header{border-bottom:2px solid var(--ink);padding:18px 0}
h1{font:normal clamp(1.3rem,2.1vw,2rem)/1.15 Georgia,serif;letter-spacing:-.035em}
h1 span{color:#52726b}
small,.caption,header strong{display:block;font:bold .74rem/1.5 "Avenir Next",system-ui,sans-serif;
  letter-spacing:.13em;text-transform:uppercase}
header strong,small{color:var(--rust)}
header p,.hint{font-size:.9rem}
nav{padding:14px 0}
button,a{color:inherit;font:inherit;cursor:pointer;font-size:.92rem;font-weight:650}
button{border:1px solid var(--rule);border-radius:3px;padding:7px 12px;background:transparent;min-height:40px}
button:hover:not(:disabled),.link:hover{background:#e0eae4}
button:disabled{opacity:.45;cursor:default}
:focus-visible{outline:3px solid var(--rust);outline-offset:3px}
.sequence{gap:5px;flex-wrap:wrap}
.sequence button{min-width:39px;padding:6px;border:0;font-variant-numeric:tabular-nums}
button[aria-current],button[aria-current]:hover:not(:disabled){background:var(--ink);color:white}
article{display:grid;grid-template-columns:minmax(0,1.65fr) minmax(320px,1fr);gap:0 clamp(24px,4vw,66px);
  grid-template-areas:"map question" "map detail";grid-template-rows:auto 1fr}
.question{grid-area:question;border-top:1px solid var(--rule);padding-top:20px}
h2{font:normal clamp(1.75rem,2.6vw,2.85rem)/1.12 Georgia,serif;letter-spacing:-.025em;margin:12px 0 22px}
.detail{grid-area:detail}
ol{padding:0;list-style-position:inside;margin:6px 0 24px}
li{border-bottom:1px solid var(--rule);padding:10px 0;font-size:1.08rem}
li::marker{font-weight:bold;color:var(--rust)}
.detail p{margin:6px 0 20px}
.map{grid-area:map;align-self:start;background:#e2e8df}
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
"""

_SCRIPT = """
const tasks = [...document.querySelectorAll("article")];
const bar = document.querySelector("nav");
const jumps = [...bar.querySelectorAll(".sequence button")];
const back = bar.querySelector("#prev"), next = bar.querySelector("#next");
let current = 0;
function mark(buttons,index){
  buttons.forEach((b,i)=>i===index ? b.setAttribute("aria-current","step") : b.removeAttribute("aria-current"));
}
function show(index){
  if(index<0 || index>=tasks.length) return;
  current = index;
  tasks.forEach((task,i)=>task.hidden=i!==index);
  mark(jumps,index);
  back.disabled = index===0;
  next.disabled = index===tasks.length-1;
  bar.querySelector("#count").textContent = "Task " + (index+1) + " of " + tasks.length;
}
function move(index){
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
jumps.forEach((b,i)=>b.onclick=()=>move(i));
back.onclick=()=>move(current-1);
next.onclick=()=>move(current+1);
document.addEventListener("keydown",event=>{
  if(event.altKey||event.ctrlKey||event.metaKey||event.shiftKey) return;
  if(event.key==="ArrowLeft" || event.key==="ArrowRight"){
    event.preventDefault();
    move(current+(event.key==="ArrowRight" ? 1 : -1));
  }
});
bar.hidden=false;
show(0);
"""


def _text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected nonempty rehearsal text")
    return escape(value)


def _task(item, index):
    fields = {"code", "task", "audience", "question", "choices", "sheets", "scale"}
    if not isinstance(item, dict) or set(item) != fields:
        raise ValueError("Only public rehearsal fields are permitted")
    choices, sheets = item["choices"], item["sheets"]
    if (type(item["scale"]) is not int or item["scale"] < 1
            or not isinstance(choices, list) or len(choices) != 4
            or not isinstance(sheets, list) or not 1 <= len(sheets) <= 3):
        raise ValueError("Invalid rehearsal choices, scale or sheet count")
    controls, pages = [], []
    for number, src in enumerate(sheets, 1):
        if not isinstance(src, str) or not re.fullmatch(r"maps/[A-Za-z0-9_-]+\.png", src):
            raise ValueError("Expected a local map sheet")
        title = f"Sheet {number} of {len(sheets)}"
        controls.append(f'<button aria-controls="page-{index}-{number}">Sheet {number}</button>')
        pages.append(f"""<figure id="page-{index}-{number}">
<a href="{src}" target="_blank" rel="noopener" aria-label="Open {title} at full size in a new tab">
<img src="{src}" loading="lazy" alt="Task {index} · {title} · synthetic map"></a>
<figcaption class="line">Print scale 1:{item['scale']:,}
<a class="link" href="{src}" target="_blank" rel="noopener">Full size ↗</a></figcaption></figure>""")
    options = "".join(f"<li>{_text(choice)}</li>" for choice in choices)
    return f"""<article aria-labelledby="question-{index}">
<div class="question"><small>Task {index:02} · {_text(item['code'])}</small>
<h2 id="question-{index}" tabindex="-1">{_text(item['question'])}</h2></div>
<div class="map">
<div class="line"><div class="switch sheet" hidden>{''.join(controls)}</div>
<span class="hidden" role="status"></span></div>
{''.join(pages)}</div>
<div class="detail">
<div class="caption">Answer choices</div><ol type="A">{options}</ol>
<div class="caption">Map purpose</div><p>{_text(item['task'])}</p>
<div class="caption">Audience</div><p>{_text(item['audience'])}</p></div></article>"""


def html(deck: dict) -> str:
    """Preserve the frozen order without embedding a key or recording responses."""
    if (not isinstance(deck, dict) or set(deck) != {"version", "items"} or deck["version"] != "s13-deck-1"
            or not isinstance(deck["items"], list) or len(deck["items"]) != 12):
        raise ValueError("Expected twelve public S13 tasks")
    tasks = "".join(_task(item, i) for i, item in enumerate(deck["items"], 1))
    jumps = "".join(f'<button aria-label="Task {i}">{i:02}</button>' for i in range(1, 13))
    policy = b64encode(sha256(_SCRIPT.encode()).digest()).decode()
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src file:;
 style-src 'unsafe-inline'; script-src 'sha256-{policy}'; base-uri 'none'; form-action 'none'">
<title>Map reading · Synthetic rehearsal</title>
<style>{_STYLE}</style></head>
<body><header><h1>ChartChandler <span>/ Map reading</span></h1>
<div><strong>Synthetic rehearsal</strong><p>No participants. No responses collected.</p></div></header>
<nav aria-label="Reading tasks" hidden>
<div class="caption" id="count" aria-live="polite"></div>
<div class="sequence">{jumps}</div>
<div class="switch"><button id="prev" aria-keyshortcuts="ArrowLeft">← Previous</button>
<button id="next" aria-keyshortcuts="ArrowRight">Next →</button></div></nav>
<main>{tasks}</main>
<footer class="hint"><noscript>All tasks and sheets are shown. </noscript>
Use the left and right arrow keys to change tasks. Open a sheet in a new tab for full resolution.
Fictional geography. Do not use for navigation.</footer>
<script>{_SCRIPT}</script></body></html>
"""
