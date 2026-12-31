"""Offline worksheet. Only the local CLI can record an owner's decision."""

from base64 import b64encode
from hashlib import sha256
from html import escape
import json

from .intake.bridge import reviewed_binding


_PROMPTS = {
    "geographic_integrity": ("Geographic integrity", "Trace the route across sheet edges. Do stops, crossings and scale agree with the source?"),
    "cartographic_craft": ("Cartographic craft", "Check label placement, figure–ground contrast, symbols and legend at delivery size."),
    "aesthetic_quality": ("Aesthetic quality", "Where does your eye land? Describe how type, tone and spacing guide attention."),
    "communication_effectiveness": ("Communication effectiveness", "Try the reader’s task. What helped or got in the way?"),
}

_STYLE = """
*{box-sizing:border-box}
:root{--ink:#193b30;--accent:#924021;--rule:#bdc7bc;--paper:#faf9f3;
  color:var(--ink);background:var(--paper);font:16px/1.5 "Avenir Next",system-ui,sans-serif}
body,h1,h2,figure,p,dl,dd{margin:0}
body{overflow-wrap:anywhere}
main{max-width:1500px;margin:auto;padding:0 clamp(16px,3vw,50px) 48px}
header,nav,.proof{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px}
header{border-bottom:2px solid;padding:16px 0;margin-bottom:22px}
small,h2,header{font-size:.75rem;font-weight:700;letter-spacing:.115em;text-transform:uppercase}
header strong,small{color:var(--accent)}
h1{font:normal clamp(2.2rem,4vw,4rem)/1.1 Georgia,serif;letter-spacing:-.035em}
h2{margin:1.5rem 0 .7rem}
p,dl{margin-top:.55rem}
a,summary{color:var(--ink);text-underline-offset:3px}
nav{justify-content:start;padding:10px 0}
.sheet{margin:0;width:auto;background:transparent;border:none;color:var(--ink);padding:6px 9px}
.sheet:hover{background:#e2e7de;color:var(--ink)}
nav a,summary,.sheet{font-weight:600;font-size:.93rem;padding:6px 3px;margin-right:8px}
:focus-visible{outline:3px solid var(--accent);outline-offset:3px}
.proof{border-top:1px solid var(--rule);padding-top:8px;font-size:.9rem}
iframe,img{display:block;width:100%;height:clamp(470px,75svh,1000px);border:0;background:#e2e7de}
img{object-fit:contain;padding:8px}
[hidden]{display:none}
[aria-current]{color:var(--paper);background:var(--ink);text-decoration:none}
details{border-top:1px solid var(--rule);padding:6px 0;margin-top:14px}
details+details{margin-top:0}
summary,button,input[type=radio],.choice{cursor:pointer}
dt{font-weight:600;margin-top:.75rem}
dd,.hint,.status{font-size:.925rem}
code{display:block;font-size:.84rem;line-height:1.6;white-space:normal}
aside{border-left:4px solid var(--accent);padding:4px 14px 10px;margin-top:14px}
aside p{white-space:pre-wrap}
label{display:block;font-weight:650;margin-top:1rem}
label span{display:block;font-size:.92rem;font-weight:400;margin:.15rem 0 .4rem}
textarea,button{font:inherit;color:inherit;border:1px solid #819689;border-radius:3px;padding:10px}
textarea{display:block;resize:vertical;width:100%;background:#fff}
fieldset{border:0;padding:0;margin:1.6rem 0 0;min-width:0}
legend{padding:0;font:1.65rem Georgia,serif}
.choice{margin:.45rem 0}
input{accent-color:var(--ink);margin:0 .4rem 0 0}
.choice:has(:disabled){color:#606d64;cursor:default}
button{width:100%;background:var(--ink);color:white;font-weight:600;margin:18px 0 6px}
button:hover{background:#285642}
.status{color:var(--accent)}
.drafts{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
.drafts button{background:transparent;color:var(--ink);width:auto;margin:0;font-size:.93rem;padding:6px 12px}
.drafts button:hover{background:#e2e7de}
@media(min-width:900px) and (min-height:690px){
  main{display:grid;grid-template-columns:minmax(0,1.65fr) minmax(340px,1fr);gap:0 clamp(28px,4vw,64px)}
  header{grid-column:1/-1}
  figure{align-self:start;position:sticky;top:12px}
}
@media(max-width:899px){img{height:auto}figure{margin-bottom:28px}}
"""

_SCRIPT = r"""
const sheets = document.querySelectorAll(".sheet");
const pages = document.querySelectorAll(".sheets a");
sheets.forEach((sheet, index) => {
  sheet.addEventListener("click", () => {
    sheets.forEach((button, i) => {
      pages[i].hidden = i !== index;
      if (i === index) button.setAttribute("aria-current", "page");
      else button.removeAttribute("aria-current");
    });
  });
});
const form = document.querySelector("form");
const draft = JSON.parse(document.getElementById("template").textContent);
const revision = form.elements.revision;
function validate(field) {
  const text = field.value.trim();
  const placeholder = /^(unknown|unverified|n\/a|tbd|pending|todo|none|ok)$/i;
  const valid = /[\p{L}\p{N}]/u.test(text) && !placeholder.test(text) && [...text].length <= 1024;
  field.setCustomValidity(valid ? "" : "Describe a specific observation in 1–1024 characters.");
}
function refresh() {
  const repair = form.elements.decision.value === "repair";
  revision.parentElement.hidden = revision.disabled = !repair;
  revision.required = repair;
  for (const field of form.querySelectorAll("textarea")) validate(field);
  document.getElementById("status").textContent = "";
}
form.addEventListener("input", refresh);
window.addEventListener("pageshow", refresh);
refresh();
form.addEventListener("submit", event => {
  event.preventDefault();
  refresh();
  if (!form.reportValidity()) return;
  const note = key => form.elements[key].value.trim();
  draft.decision = form.elements.decision.value;
  draft.reason = note("reason");
  draft.revision = revision.disabled ? "" : note("revision");
  for (const key of Object.keys(draft.dimensions)) draft.dimensions[key] = note(key);
  download("decision.json", draft);
  document.getElementById("status").textContent = "Download requested. Owner confirmation is still required.";
});
function asFile(data) {
  return new Blob([JSON.stringify(data, null, 2) + "\n"], {type:"application/json"});
}
function download(name, data) {
  const file = asFile(data);
  const link = document.createElement("a");
  link.href = URL.createObjectURL(file);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}
const picker = document.getElementById("notes-file");
const message = document.getElementById("notes-status");
const scope = {version:"human-review-notes-1", review_version:draft.version,
               binding:draft.binding, repeat:draft.repeat};
const keys = [...Object.keys(draft.dimensions), "reason", "revision"];
function notes() {
  return Object.fromEntries(keys.map(key => [key, form.elements[key].value]));
}
const limit = 1024 * 1024;
document.getElementById("save-notes").onclick = () => {
  const data = {...scope, notes:notes()};
  if (asFile(data).size > limit) {
    message.textContent = "Notes exceed 1 MB. Shorten the text before saving.";
    return;
  }
  download("review-notes.json", data);
  message.textContent = "Save review-notes.json outside this folder. Only your notes are included.";
};
document.getElementById("resume-notes").onclick = () => picker.click();
picker.onchange = async () => {
  const file = picker.files[0];
  if (!file) return;
  picker.value = "";
  message.textContent = "Reading notes…";
  try {
    if (file.size > limit) throw Error();
    const raw = new TextDecoder("utf-8", {fatal:true}).decode(await file.arrayBuffer());
    const saved = JSON.parse(raw);
    if (!keys.every(key => typeof saved.notes[key] === "string")) throw Error();
    const restored = Object.fromEntries(keys.map(key => [key, saved.notes[key]]));
    // Only reopen an unmodified-format worksheet for this exact pair. A
    // decision file, extra keys and duplicate properties must all fail closed.
    if (raw.trim() !== JSON.stringify({...scope, notes:restored}, null, 2)) throw Error();
    if (form.elements.decision.value || Object.values(notes()).some(text => text !== "")) {
      message.textContent = "Your current work is intact. Open this page in a fresh tab to resume notes.";
      return;
    }
    for (const key of keys) form.elements[key].value = restored[key];
    refresh();
    message.textContent = "Notes restored. Choose a decision before downloading." +
      (restored.revision ? " Choose Request a revision to see your draft change." : "");
  } catch {
    message.textContent = "Could not restore notes. Choose the original review-notes.json for this exact candidate and run.";
  }
};
"""


def _identity(label, binding, manifest):
    fields = {k: v for k, v in binding.items() if k != "artifacts"}
    rows = "".join(f"<dt>{escape(k)}</dt><dd><code>{escape(v)}</code></dd>"
                   for k, v in [*sorted(fields.items()), *sorted(binding["artifacts"].items())])
    return f"""<details><summary>{label} · SHA-256</summary><dl>{rows}</dl>
    <a href="{manifest}" target="_blank" rel="noopener">Candidate manifest ↗</a></details>"""


def _proof(binding, count):
    def link(path, label):
        return f'<a href="artifacts/{path}" target="_blank" rel="noopener">{label} ↗</a>'

    if binding["medium"] == "web":
        preview = ('<iframe sandbox="allow-scripts" title="Interactive atlas" '
                   'src="artifacts/index.html?sheet=1"></iframe>')
        links = "".join(link(f"index.html?sheet={i}", f"Sheet {i}") for i in range(1, count + 1))
        hint = "Try each sheet with the keyboard and at different zoom levels."
    else:
        pages = [f"page-{i:02}.png" for i in range(1, count + 1)]
        if any(name not in binding["artifacts"] for name in pages):
            raise ValueError("Missing review sheet")
        preview = "".join(
            f'<a href="artifacts/{name}" target="_blank" rel="noopener" {"" if i == 1 else "hidden"}>'
            f'<img src="artifacts/{name}" alt="Sheet {i} of {count} · full resolution"></a>'
            for i, name in enumerate(pages, 1)
        )
        links = '<button class="sheet" aria-current="page">Sheet 1</button>'
        links += "".join(f'<button class="sheet">Sheet {i}</button>' for i in range(2, count + 1))
        links += link("atlas.pdf", "Open PDF")
        hint = "Open the PDF at actual size. Select the image for full resolution."
    return f"""<figure><div class="proof"><strong>{count} sheet{'s' if count != 1 else ''}</strong>
    <span>{hint}</span></div><nav aria-label="View sheets">{links}</nav>
    <div class="sheets">{preview}</div></figure>"""


def _note(name, title, prompt):
    state = "hidden" if name == "revision" else ""
    return f"""<label {state}>{title}<span>{prompt}</span>
    <textarea name="{name}" rows="3" required></textarea></label>"""


def html(form, spec, qa, can_approve: bool, *, revision=None) -> str:
    """Display the frozen proposal export and preserve its exact review bindings."""
    binding = form["binding"]
    count = reviewed_binding(spec)["page_count"]
    policy = b64encode(sha256(_SCRIPT.encode()).digest()).decode()
    checks = "".join(
        f'<dt>{escape(c["id"])} · {escape(c["verdict"])}</dt><dd>{escape(str(c["observed"]))}</dd>'
        for c in qa["checks"]
    )
    notes = "".join(_note(name, *prompt) for name, prompt in _PROMPTS.items())
    pair = _identity("Second run", form["repeat"], "repeat-candidate.json") if form["repeat"] else ""
    repeat_report = ('<a href="repeat-qa.json" target="_blank" rel="noopener">Second report ↗</a>'
                     if form["repeat"] else "")
    change = ""
    if revision:
        change = f"""<aside><small>Requested change</small><p>{escape(revision['request'])}</p>
        <small>Response</small><p>{escape(revision['response'])}</p>
        <a href="revision.json" target="_blank" rel="noopener">Revision history ↗</a></aside>"""
    notice = "" if can_approve else (
        '<p class="status">Approval needs matching clean and recovered runs with passing machine checks.</p>'
    )
    payload = json.dumps(form, sort_keys=True).replace("<", r"\u003c")
    title = escape(spec["title"])
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src file:;
 frame-src file:; style-src 'unsafe-inline'; script-src 'sha256-{policy}'; base-uri 'none'; form-action 'none'">
<title>{title} · Cartographic review</title>
<style>{_STYLE}</style></head>
<body><main>
<header>ChartChandler · Cartographic review<strong>Synthetic test · No navigation or publication</strong></header>
{_proof(binding, count)}
<section><small>{escape(binding['medium'])} · Candidate {escape(binding['candidate_sha256'][:12])}</small>
<h1>{title}</h1>
<p>{escape(spec["purpose"])}</p><p><strong>Audience</strong> · {escape(spec["audience"])}</p>
{change}
<details><summary>Design choices</summary><p>{escape(spec['medium_rationale'])}</p>
<a href="spec.json" target="_blank" rel="noopener">MapSpec ↗</a></details>
<details><summary>Independent checks</summary><dl>{checks}</dl>
<a href="qa-report.json" target="_blank" rel="noopener">QA report ↗</a> {repeat_report}</details>
{_identity("Candidate", binding, "candidate-manifest.json")}{pair}
<h2>Review notes</h2>
<div class="drafts">
<button id="save-notes">Save notes</button><button id="resume-notes">Resume notes</button>
<input type="file" hidden accept="application/json,.json" id="notes-file">
</div>
<p class="hint">Save before closing. Resuming restores text only. You’ll choose the decision again.</p>
<div class="status" role="status" id="notes-status"></div>
<p class="hint">Name the sheet and feature for each observation. Each answer needs 1–1024 characters.</p>
<noscript>Enable JavaScript to download your notes or complete template.json by hand.</noscript>
<form autocomplete="off">
{notes}
<fieldset><legend>Decision</legend>
<label class="choice"><input type="radio" name="decision" value="approve" required {'' if can_approve else 'disabled'}>Approve this candidate</label>
{notice}
<label class="choice"><input type="radio" name="decision" value="repair" required>Request a revision</label>
<label class="choice"><input type="radio" name="decision" value="reject" required>Reject this candidate</label>
</fieldset>
{_note("reason", "Reason", "Explain how the evidence supports this decision.")}
{_note("revision", "Requested change", "What should change, where, and how will you check it?")}
<button type="submit">Download decision.json</button>
<div class="status" role="status" id="status"></div>
<p class="hint">This unsigned file stays local. Save it outside the review directory. Only the owner can record the decision.</p>
<details><summary>Record in the local CLI</summary>
<p>Replace DIRECTORY with this review folder and DECISION_FILE with the downloaded file path.</p>
<code>chart-chandler record-review {escape(binding["job_id"])} DIRECTORY DECISION_FILE --confirm-owner-review</code></details>
</form></section></main>
<script type="application/json" id="template">{payload}</script>
<script>{_SCRIPT}</script>
</body></html>
"""
