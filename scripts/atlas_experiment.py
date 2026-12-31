"""Plan, render and inspect synthetic S10–S12 trials without touching the operator ledger."""
import argparse
import json
from pathlib import Path
import tempfile
from time import perf_counter

from chart_chandler.contracts import ROOT, canonical, digest, save
from chart_chandler.data.atlas import PROFILES, draft
from chart_chandler.design.registry import EXPLORATION, briefs, explore, profiles, verify
from chart_chandler.evaluate.registry import inspect_profile, inspect_pdf, blind_suite, verify_colors
from chart_chandler.runner import Runner
from chart_chandler.workflow import hashes

if __package__:
    from .atlas import run
    from .atlas_review import collect
else:
    from atlas import run
    from atlas_review import collect


# A historical comparison follows its registered briefs as the live catalog grows.
COHORT = tuple(dict.fromkeys(brief["source"] for brief in briefs()))


def plan(seed, *, version=EXPLORATION):
    entries = profiles()
    checks = [inspect_profile(p, version=version) for p in entries]
    if not all(r["verdict"] == "pass" and r["sha256"] == p["sha256"]
               for r, p in zip(checks, entries, strict=True)):
        raise ValueError("Independent registry check failed")
    tasks, unique = [], set()
    for brief in briefs():
        task = {}
        for key, limit in (("baseline", 1), ("comparison", 3)):
            proposal = explore(brief, limit=limit, seed=seed, version=version)
            verify(proposal)
            verify_colors(proposal)
            for candidate in proposal["candidates"]:
                slug, style = brief["source"], candidate["profile_id"]
                for medium in ("print", "web"):
                    if candidate["spec_sha256"][medium] != digest(draft(slug, medium, style)):
                        raise ValueError("Plan does not match the draft")
                unique.add((slug, style))
            task[key] = proposal
        tasks.append(task)
    if unique != {(s, p) for s in COHORT for p in PROFILES}:
        raise ValueError("Render only a complete planned comparison")
    return dict(seed=seed, profiles=entries, preflight=checks, tasks=tasks)


def verify_plans(plans, expected_digest):
    # Recover the original ranking and preflight for every task. Compare
    # canonical bytes so a mixed revision or type change cannot pass replay.
    try:
        version = plans["tasks"][0]["comparison"]["version"]
        rebuilt = plan(plans["seed"], version=version)
        if digest(plans) != expected_digest or canonical(plans) != canonical(rebuilt):
            raise ValueError("The registered plans have changed")
    except (IndexError, KeyError, TypeError) as exc:
        raise ValueError("Incomplete exploration record") from exc


def render(seed):
    (ROOT/"runs").mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(dir=ROOT/"runs", prefix="explore-"))
    print(root, flush=True)
    proposals = plan(seed)
    save(root/"plans.json", proposals)
    # The same map can be inspected for several tasks. Produce each exact
    # source/style pair once per medium and repeat with an injected interruption.
    start = perf_counter()
    run(root, COHORT, PROFILES)
    save(root/"experiment.json", dict(plans_sha256=digest(proposals),
         elapsed_s=round(perf_counter()-start, 3), cost_usd=0, accepted=False))
    return root


def timing(events):
    render_start, duration = None, 0
    for event in events:
        if event["state"] != "RENDERING":
            continue
        if event["detail"] == "start":
            render_start = event["at"]
        elif event["detail"] == "checkpoint" and render_start is not None:
            duration += event["at"] - render_start
            render_start = None
    if duration <= 0 or render_start is not None:
        raise ValueError("Invalid clean timing trace")
    return dict(render_s=round(duration, 3), total_s=round(events[-1]["at"] - events[0]["at"], 3))


def inspect(root):
    def read(name):
        return json.loads((root/name).read_bytes())

    info, plans = read("experiment.json"), read("plans.json")
    verify_plans(plans, info["plans_sha256"])
    records = read("pairs.json")
    if [(r["source"], r["profile"]) for r in records] != [(s, p) for s in COHORT for p in PROFILES]:
        raise ValueError("Expected all planned jobs in order")
    viewer = Path(tempfile.mkdtemp(dir=ROOT/"runs", prefix="treatments-"))
    jobs = Runner(root)
    series, paths = [], {}
    for i, record in enumerate(records):
        slug, profile = record["source"], record["profile"]
        dest = viewer/str(i)
        # collect verifies both media against A6 and the whole interruption history.
        view = collect(root, record, dest)
        evidence = json.loads((dest/"evidence.json").read_bytes())
        final = evidence["placements"][-1]
        paths[slug, profile] = dest/final/"atlas.pdf"
        measured = inspect_pdf(paths[slug, profile], slug, profile)
        save(dest/"inspection.json", measured)
        if measured["verdict"] != "pass":
            raise ValueError(f"Independent inspection blocked {dest}: {measured['findings']}")
        times = {}
        for medium, pair in record["jobs"].items():
            for job in pair:
                if json.loads((root/job/"spec.json").read_bytes()) != draft(slug, medium, profile):
                    raise ValueError("Job outside planned scope")
            times[medium] = timing(jobs.events(pair[-1]))
        series.append(dict(source=slug, profile=profile, title=view["title"], folder=str(i),
            final=final, timings=times, pages=evidence["pages"], repairs=evidence["repairs_per_job"],
            atlas_hash=evidence["atlas_sha256"], source_hash=evidence["source_sha256"],
            images=evidence["print_pixels_sha256"], web=evidence["web_sha256"]))
    for slug in COHORT:
        group = [row for row in series if row["source"] == slug]
        if (len({(r["atlas_hash"], r["source_hash"]) for r in group}) != 1
                or len({tuple(r["images"]) for r in group}) != 3 or len({r["web"] for r in group}) != 3):
            raise ValueError("Expected shared geography and distinct renderings")
    challenge = blind_suite(paths, seed=plans["seed"])
    save(viewer/"challenge.json", challenge)
    if challenge["verdict"] != "pass":
        raise ValueError(f"Inspect failed cases in {viewer}/challenge.json")
    report = dict(info, plans=plans, series=series, challenge_sha256=digest(challenge))
    save(viewer/"results.json", report)
    template = (ROOT/"apps/map-export/treatments.html").read_text()
    (viewer/"index.html").write_text(template.replace("__RESULTS__", canonical(report).decode().replace("<", r"\u003c")))
    save(viewer/"manifest.json", dict(accepted=False, sha256=hashes(viewer)))
    print(viewer, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inspect", type=Path, help="Recheck completed synthetic jobs and create a new comparison")
    parser.add_argument("--seed", type=int, default=731)
    parser.add_argument("--render-only", action="store_true")
    args = parser.parse_args()
    if args.inspect and args.render_only:
        parser.error("Select either inspection or rendering")
    directory = args.inspect.resolve() if args.inspect else render(args.seed)
    if not args.render_only:
        inspect(directory)
