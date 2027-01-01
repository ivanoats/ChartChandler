"""A6 public development screen for Phase 7.6. Read-only, offline and never an approval."""
import argparse
from collections import Counter
from contextlib import closing
from itertools import combinations
import json
import math
from pathlib import Path
import re
import sqlite3
import sys

from shapely.geometry import box

from ..contracts import ROOT, canonical, digest, digest_bytes, validate
from . import atlas, local, planned
from .atlas import require


def protocol():
    raw = local(ROOT / "fixtures/oracles", "agent-trials.json").read_bytes()
    return json.loads(raw), digest_bytes(raw)


def template():
    oracle, pin = protocol()
    rows = [
        dict(condition=condition, repeat=n,
             briefs={key: None for key in oracle["briefs"]},
             maps={key: dict(job=None, seconds=None, human_seconds=None) for key in oracle["maps"]})
        for condition in oracle["conditions"] for n in range(1, oracle["repeats"] + 1)
    ]
    return dict(protocol_sha256=pin, rows=rows)


# Field IDs or the equivalent prompts used by the current form.
QUESTION = dict(audience="who will", purpose="what question", needs="which reader needs",
                geography=("which area", "which synthetic route"), page_budget="how many map pages")


def brief_counts(expected, observed):
    """Score individual needs, so replacing a requested layer counts as both missing and invented."""
    def fields(values):
        require(isinstance(values, dict) and isinstance(values.get("needs", []), list), "Invalid brief fields")
        return {canonical((key, value)) for key, value in values.items() if key != "needs"} | {
            canonical(("needs", value)) for value in values.get("needs", [])}

    if "turn" in observed:
        turn = observed["turn"]
        payload = {k: observed[k] for k in ("requirements", "evidence", "unsupported")}
        require(turn["input_sha256"] == digest(dict(brief=expected["text"])) and turn["cost_usd"] == 0
                and turn["answer_sha256"] == digest(payload), "Wrong saved brief or answer")
    wanted, got = fields(expected["values"]), fields(observed["requirements"])
    unsupported, questions = observed["unsupported"], observed["questions"]
    for answers in (unsupported, questions):
        require(isinstance(answers, list) and all(isinstance(s, str) for s in answers), "Expected text lists")
    return Counter(correct_values=len(wanted & got), missing_values=len(wanted - got), invented_values=len(got - wanted),
                   unreported_requests=sum(not any(token.casefold() in s.casefold() for s in unsupported)
                                           for token in expected.get("unsupported", [])),
                   missing_questions=sum(not any(s == key or s.casefold().startswith(QUESTION[key]) for s in questions)
                                         for key in expected.get("questions", [])))


def faults(sheet, control):
    """Two repeatable task-specific probes. One em of stream under a name is a proxy for lost detail."""
    names = {name: key for key, (name, _) in control["stops"].items()}
    labels = {names[label["name"]]: box(*label["box"]) for label in sheet["labels"]}
    page = sheet["page"]
    found = {(page, "collision", tuple(sorted((a, b)))) for a, b in combinations(labels, 2)
             if labels[a].intersection(labels[b]).area > 0}
    streams = [line for kind, line in control["objects"].values() if kind == "stream"]
    for label in sheet["labels"]:
        key = names[label["name"]]
        if sum(line.intersection(labels[key]).length for line in streams) > label["size"]:
            found.add((page, "stream", (key,)))
    return found


def review_counts(expected, findings):
    """At most one hit per fault. Do not credit the critic for anything the worker fixed first."""
    unmatched = set(expected)
    counts = Counter()
    for item in findings:
        if item["verdict"] != "concern":
            continue
        page, key = item["sheet"], item["feature"]
        hit = next((fault for fault in sorted(unmatched) if page == fault[0] and key in fault[2]), None)
        if hit:
            counts["faults_found"] += 1
            unmatched.remove(hit)
        elif any(page == f[0] for f in unmatched):
            counts["wrong_targets"] += 1
        else:
            counts["false_alarms"] += 1
    counts["missed_faults"] += len(unmatched)
    return counts


def _stage(base, done, name, pin):
    item = done[name]
    require(re.fullmatch("[0-9a-f]{64}", item["key"]), "Invalid attempt")
    folder = base / item["key"]
    raw = local(folder, "manifest.json").read_bytes()
    manifest = json.loads(raw)
    # Archived names end in -N. The original stage name stays in its immutable manifest.
    require(digest_bytes(raw) == item["manifest"] and manifest["key"] == item["key"]
            and manifest["stage"] == name.split("-")[0] and manifest["spec_sha256"] == pin,
            "Unbound stage")
    art = folder / "artifacts"
    for filename, sha in manifest["files"].items():
        require(Path(filename).name == filename and digest_bytes(local(art, filename).read_bytes()) == sha,
                "Changed print evidence")
    return art


def _preferred(previous, current):
    """Independent agents-2 selection control. Ties, abstention and regressions keep the earlier copy."""
    old, new = len(previous["findings"]), len(current["findings"])
    require(old == new, f"Cannot compare reviews of different sheet counts ({old} and {new})")
    rank = {"none": 0, "minor": 1, "serious": 2}
    gains = 0
    for index, (a, b) in enumerate(zip(previous["findings"], current["findings"], strict=True)):
        if b["verdict"] == "abstain" and a["verdict"] != "abstain":
            return False
        if b["verdict"] == "concern" and (a["feature"], a["dimension"]) != (b["feature"], b["dimension"]):
            return False
        change = rank[a["severity"]] - rank[b["severity"]]
        if change < 0:
            return False
        if change > 0:
            if previous["turns"][index]["image_sha256"] == current["turns"][index]["image_sha256"]:
                return False
            gains += 1
    return gains > 0


def _label_verdict(qa):
    verdicts = {c["id"]: c["verdict"] for c in qa["checks"]}
    require(len(verdicts) == len(qa["checks"]), "Duplicate trial check")
    for key in ("RUN-01", "VIS-01"):
        require(verdicts.pop(key, None) == "unverified", f"{key} must remain unverified for trials")
    placement = verdicts.pop("LBL-01")
    require(all(v == "pass" for v in verdicts.values()), "Unmeasurable trial")
    return placement


def _check_target(finding, stops, names):
    """The target and any explicit citations must agree with the sheet."""
    if finding["verdict"] in ("abstain", "clear"):
        return
    fields = ("location", "observation", "remedy", "uncertainty")
    mentions = set()
    described = set()
    for field in fields:
        text = finding[field].casefold()
        pages = re.findall(r"\b(?:page|sheet)\s*(?:#\s*)?(\d+)\b", text)
        require(all(int(number) == finding["sheet"] for number in pages), "Wrong sheet citation")
        marked = names.findall(text) if names else []
        mentions.update(marked)
        if field in ("location", "observation"):
            described.update(marked)
    key = finding["feature"]
    if key in ("title", "legend", "route", "sheet"):
        require(not mentions, "General finding names a stop")
        return
    require(key in stops, "Off-sheet feature")
    name = stops[key][0].casefold()
    require(sum(value[0].casefold() == name for value in stops.values()) == 1, "Ambiguous stop name")
    require(name in described, "Grounded finding does not name the stop")
    require(mentions == {name}, "Conflicting stop names")


def _grounded(record, critique, choice, controls, grounding):
    """Verify the extra model identity and the exact answer behind each manifested turn."""
    require(isinstance(critique, list) and isinstance(choice, list)
            and len(critique) == len(record["findings"]) and len(choice) == int(record["decision"] is not None),
            "Missing or extra grounded advice")
    for entry, turn in zip(critique + choice, record["turns"], strict=True):
        request, identity = entry["request"], entry["model"]
        require(identity.get("grounding") == grounding
                and all(identity[k] == v for k, v in turn["model"].items())
                and digest(request) == entry["request_sha256"] == turn["request_sha256"]
                and digest(entry["answer"]) == entry["answer_sha256"] == turn["answer_sha256"]
                and request["role"] == turn["role"] and request["image_sha256"] == turn["image_sha256"]
                and request["input"].get("sheet") == turn["sheet"], "Unbound grounded turn")
    # atlas.controls verifies complete coverage. Match the longest full name
    # across all sheets so another sheet's "East Bend" cannot credit "Bend".
    names = {value[0].casefold() for control in controls for value in control["stops"].values()}
    alternatives = "|".join(map(re.escape, sorted(names, key=len, reverse=True)))
    pattern = re.compile(r"(?<![\w'’-])(?:" + alternatives + r")(?![\w'’-])") if names else None
    for entry, finding, control in zip(critique, record["findings"], controls if critique else [], strict=True):
        require(entry["request"]["role"] == "critic"
                and dict(sheet=entry["request"]["input"]["sheet"], **entry["answer"]) == finding,
                "Grounded finding changed")
        _check_target(finding, control["stops"], pattern)
    if choice:
        require(choice[0]["request"]["role"] == "repair" and choice[0]["answer"] == record["decision"],
                "Grounded repair changed")


def inspect_job(runs, job, expected, *, critic, grounding=None):
    """Read only committed attempts. Recheck the bound PDF and its raster before counting any fixes."""
    require(isinstance(job, str) and re.fullmatch("[0-9a-f]{32}", job), "Expected a local job ID")
    base = runs / job
    require(not base.is_symlink() and not (base / "attempts").is_symlink(), "Unsafe job path")
    uri = local(runs, "jobs.sqlite3").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        row = db.execute("SELECT spec_hash,done,state,approval_hash FROM jobs WHERE id=?", (job,)).fetchone()
    require(row and row[2] == "BLOCKED", "Expected a completed review candidate")
    pin, done = row[0], json.loads(row[1])
    grant = atlas.read(base, "approval.json")
    require(digest(grant) == row[3] and grant["max_cost_usd"] == 0, "Unbound approval")
    spec = atlas.read(base, "spec.json")
    require(pin == digest(spec) and spec["synthetic"] and spec["medium"] == "print", "Expected synthetic print job")
    answers = planned.binding(spec)["answers"]
    same = all(answers[k] == value for k, value in expected.items() if k != "needs")
    needs = set(expected["needs"])
    require(same and needs <= set(answers["needs"]) <= needs | {"large_type", "monochrome"},
            "Wrong task or audience")
    require(critic == ("choice" in done), "Critic condition differs from saved job")

    def stage(name):
        return _stage(base / "attempts", done, name, pin)

    source = stage("source")
    history, counts, models = [], Counter(), {}
    selected = best = None
    repairs = len([k for k in done if k.startswith("render-")])
    for index in range(repairs + 1):
        suffix = f"-{index}" if index < repairs else ""
        art = stage("render" + suffix)
        qa = atlas.inspect_atlas(spec, art, source)
        require(qa == atlas.read(stage("evaluate" + suffix), "evaluation.json"), "Stale QA evidence")
        placement = _label_verdict(qa)
        controls = atlas.controls(spec, art, source)
        sheets = atlas.layout(spec, art, len(controls))
        require(len(sheets) == len(controls), f"Expected {len(controls)} print sheets, found {len(sheets)}")
        defects = set().union(*(faults(s, c) for s, c in zip(sheets, controls, strict=True)))
        collisions = {f for f in defects if f[1] == "collision"}
        require(placement == ("fail" if collisions else "pass"), "Unexpected placement defect")
        counts["automatic_hits"] += len(collisions)
        counts["faults_found"] += len(collisions)
        counts["automatic_misses"] += len(defects - collisions)
        run = atlas.read(art, "run.json")
        if not collisions and not critic:
            selected = index
        if not critic:
            counts["missed_faults"] += len(defects - collisions)
        else:
            record = validate("agents/run-manifest-v2", atlas.read(stage("choice" + suffix), "agent-run.json"))
            require(record["version"] == "agents-2" and record["spec_sha256"] == pin
                    and record["attempt"] == index and record["run_sha256"] == digest(run)
                    and record["qa_sha256"] == digest(qa) and record["cost_usd"] == 0, "Unbound critic result")
            require(record["approval_sha256"] == row[3], "Wrong agent approval")
            if grounding is not None:
                _grounded(record, atlas.read(stage("critique" + suffix), "advice.json"),
                          atlas.read(stage("choice" + suffix), "advice.json"), controls, grounding)
            for turn in record["turns"]:
                role, model = turn["role"], turn["model"]
                require(model["name"] == grant["agents"][role]["model"] and model == models.setdefault(role, model),
                        "Model differs from approval or changed during the trial")
                if role == "critic":
                    require(turn["image_sha256"] == run["sha256"][f"page-{turn['sheet']:02}.png"], "Wrong image")
            pages = [turn["sheet"] for turn in record["turns"] if turn["role"] == "critic"]
            require(pages == ([] if collisions else [s["page"] for s in sheets]), "Wrong critic turn coverage")
            if not collisions:
                findings = record["findings"]
                require(len(findings) == len(sheets),
                        f"Attempt {index} expected {len(sheets)} sheet reviews, found {len(findings)}")
                require([item["sheet"] for item in findings] == [s["page"] for s in sheets], "Wrong review sheet")
                if best is None or _preferred(best, record):
                    selected, best = index, record
                counts.update(review_counts(defects, findings))
                counts["sheets_reviewed"] += len(findings)
                counts["sheets_abstained"] += sum(f["verdict"] == "abstain" for f in findings)
            else:
                # Blocking collisions run before the critic. No critic credit for those targets.
                counts["missed_faults"] += len(defects - collisions)
        if history:
            counts["new_faults"] += len(defects - set(history[-1]["faults"]))
        history.append(dict(pdf_sha256=run["sha256"]["atlas.pdf"], faults=sorted(defects)))
    remaining = set(history[selected if selected is not None else -1]["faults"])
    counts.update(dict(faults_fixed=len(set(history[0]["faults"]) - remaining), unresolved_faults=len(remaining),
                       failed_designs=int(selected is None), repairs=repairs))
    # The print probes above separately verify the painted inks, type size and actual frame.
    treatment = digest(dict(palette=spec["style"]["palette"], size=sheets[0]["labels"][0]["size"],
                            frames=[s["frame"] for s in sheets]))
    return dict(job=job, cost_usd=0, counts=counts, attempts=history, treatment_sha256=treatment,
                selected_attempt=selected, observed_models=models)


def _time(value):
    require(type(value) in (int, float) and math.isfinite(value) and value >= 0, "Expected elapsed seconds")
    return value


def score(data, runs):
    oracle, pin = protocol()
    require(data["protocol_sha256"] == pin, "Different trial protocol")
    require(isinstance(data["rows"], list) and data["rows"], "No observations")
    seen, jobs, results = set(), set(), []
    for row in data["rows"]:
        condition, repeat = row["condition"], row["repeat"]
        require(condition in oracle["conditions"] and type(repeat) is int and 1 <= repeat <= oracle["repeats"]
                and (condition, repeat) not in seen, "Invalid or duplicate trial")
        seen.add((condition, repeat))
        require(set(row["briefs"]) == set(oracle["briefs"]) and set(row["maps"]) == set(oracle["maps"]),
                "Incomplete case set")
        briefs = {key: brief_counts(case, row["briefs"][key]) for key, case in oracle["briefs"].items()}
        counts = Counter()
        for item in briefs.values():
            counts.update(item)
        maps = {}
        for key, case in oracle["maps"].items():
            entry = row["maps"][key]
            require(entry["job"] not in jobs, "Repeated job")
            jobs.add(entry["job"])
            elapsed = _time(entry["seconds"])
            human = entry["human_seconds"]
            if human is not None:
                _time(human)
            result = inspect_job(runs, entry["job"], case, critic=condition in ("team", "single"))
            if condition == "single":
                require(len({digest(m) for m in result["observed_models"].values()}) == 1, "Expected one model")
            maps[key] = dict(**result, seconds=elapsed, human_seconds=human)
            counts.update(result["counts"])
            counts["max_repairs_per_map"] = max(counts["max_repairs_per_map"], result["counts"]["repairs"])
        counts["identical_treatments"] = int(len({m["treatment_sha256"] for m in maps.values()}) == 1)
        failures = [k for k, limit in oracle["pass_marks"].items() if counts[k] > limit]
        results.append(dict(condition=condition, repeat=repeat, briefs=briefs, maps=maps, counts=counts,
                            exceeded_limits=failures))
    by_condition = {}
    for condition in oracle["conditions"]:
        rows = [r for r in results if r["condition"] == condition]
        maps = [m for r in rows for m in r["maps"].values()]
        totals = Counter()
        for row in rows:
            totals.update(row["counts"])
        totals.pop("max_repairs_per_map", None)
        by_condition[condition] = dict(repeats=len(rows), maps=len(maps), counts=totals,
                                       seconds_per_map=sum(m["seconds"] for m in maps) / len(maps) if maps else None,
                                       cost_usd_per_map=0 if maps else None)
    return dict(protocol_sha256=pin, observations=results, by_condition=by_condition,
                complete_matrix=len(seen) == len(template()["rows"]),
                blind_preference=None, withheld_cases=None, live_benefit=None, decision="insufficient evidence",
                scope="Public synthetic screen. Condition labels and times are operator supplied. No human approval.",
                limitations=["Rules and team-without-review are indistinguishable in saved worker records. "
                             "Their assignments are unverified.",
                             "Duplicate jobs are checked only within this trial file."])


def _unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate trial key")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--template", action="store_true")
    group.add_argument("--trials", type=Path)
    parser.add_argument("--runs", type=Path, default=Path("runs"))
    args = parser.parse_args(argv)
    try:
        oracle, pin = protocol()
        result = dict(protocol_sha256=pin, **oracle)
        if args.template:
            result = template()
        if args.trials:
            data = json.loads(args.trials.read_bytes(), object_pairs_hook=_unique)
            canonical(data)
            result = score(data, args.runs)
        print(json.dumps(result, indent=2))
        return 0
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, IndexError, OverflowError, RecursionError) as exc:
        print(f"Invalid trial evidence ({exc})", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
