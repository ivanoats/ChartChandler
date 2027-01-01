"""Compare completed local critic trials on the same assignment, without inference."""
import argparse
from itertools import combinations
import json
from math import fsum
from pathlib import Path

if __package__:
    from scripts import critic_capture, critic_holdout
else:
    import critic_capture
    import critic_holdout


def _summary(score):
    return {name: value for name, value in score.items() if name != "cases"}


def _correct(key, score):
    """Separate clean and faulty sheets before deciding whether a pair succeeded."""
    outcomes = {case["id"]: case["outcome"] for case in score["cases"]}
    if len(outcomes) != len(key) or outcomes.keys() != {row["id"] for row in key}:
        raise ValueError("Score does not cover this assignment")
    faults, controls = set(), set()
    for row in key:
        outcome = outcomes[row["id"]]
        if row["kind"] is None:
            if outcome == "clear":
                controls.add(row["pair"])
        elif outcome == "hit":
            faults.add(row["pair"])
    return dict(faults=faults, controls=controls, pairs=faults & controls)


def _counts(left, right, total):
    return dict(both=len(left & right), left_only=len(left - right), right_only=len(right - left),
                neither=total - len(left | right))


def _timing(activity):
    times = [v for v in activity["seconds"].values() if v is not None]
    total = fsum(times)
    return dict(measured=len(times), missing=activity["planned"] - len(times),
                total_seconds=total, mean_seconds=total / len(times) if times else None)


def compare(dataset: Path, pin: str, trials: list[tuple[Path, str]]) -> dict:
    """Rebuild the baseline and re-score the journals. Never consume saved reports."""
    if not trials:
        raise ValueError("Supply at least one completed capture")
    with critic_holdout.replay_assignment(dataset, pin) as (replay, manifest):
        key = critic_holdout.read(replay / "private/key.json")
        baseline = critic_holdout.read(replay / "private/baseline.json")
    total = baseline["pairs"]["total"]
    pairs = {row["pair"] for row in key}
    if len(key) != total * 2 or len(pairs) != total:
        raise ValueError("Inconsistent baseline pair count")
    correct = {"baseline": _correct(key, baseline)}
    runtimes = set()
    summaries = []
    for directory, proposal in trials:
        trial = critic_capture.report(directory, dataset, proposal)
        if trial["pin"] != pin or trial["mode"] != manifest["mode"]:
            raise ValueError("Trials must use the same assignment")
        runtime = trial["model"]["runtime_sha256"]
        if runtime in runtimes:
            raise ValueError("Use distinct model revisions. Compare repetitions separately.")
        runtimes.add(runtime)
        correct[proposal] = _correct(key, trial["report"])
        activity = trial["activity"]
        summaries.append(dict(model=trial["model"], proposal_sha256=proposal,
                              answers_sha256=trial["answers_sha256"], score=_summary(trial["report"]),
                              timing=_timing(activity), cost_usd_per_job=activity["cost_usd"] / activity["planned"]))

    comparisons = []
    for left, right in combinations(correct, 2):
        counts = {k: _counts(correct[left][k], correct[right][k], total) for k in ("faults", "controls", "pairs")}
        comparisons.append(dict(left=left, right=right, **counts))
    return dict(version="critic-comparison-1", pin=pin, mode=manifest["mode"], baseline=_summary(baseline),
                trials=summaries, comparisons=comparisons)


def _row(fields):
    return "| " + " | ".join(map(str, fields)) + " |"


def _fraction(part, whole):
    return f"{part}/{whole}"


def _score_row(name, score):
    faults, controls, pairs = score["faults"], score["controls"], score["pairs"]
    by_kind = score["by_kind"]
    classes = [_fraction(by_kind[k]["hits"], by_kind[k]["total"]) for k in ("stream", "road", "water")]
    fields = [name, _fraction(faults["hits"], faults["total"]), *classes,
              _fraction(controls["clear"], controls["total"]), controls["false_alarms"],
              _fraction(pairs["correct"], pairs["total"]), "Yes" if score["screen"]["criteria_met"] else "No"]
    return _row(fields)


def markdown(result):
    """Render an operator summary without per-sheet records."""
    names = {"baseline": "PDF checks"}
    rows = [f"# Critic comparison · {result['mode']}", "", f"Assignment `{result['pin']}`", "",
            "A hit requires the correct stop and feature class. A pair requires a hit and a clear control.", "",
            "| Method | Hits | Stream | Road | Water | Controls clear | False alarms | Pairs | Met screen |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
            _score_row(names["baseline"], result["baseline"])]
    for trial in result["trials"]:
        model = trial["model"]
        name = f"`{model['name']}` ({model['runtime_sha256'][:8]})"
        names[trial["proposal_sha256"]] = name
        rows.append(_score_row(name, trial["score"]))

    rows.extend(["", "## Recorded responses", "",
                 "| Model | Wrong stop | Wrong class | Abstained | Invalid | Missing "
                 "| Timed | Untimed | Mean s | USD/job |",
                 "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"])
    for trial in result["trials"]:
        score, timing = trial["score"], trial["timing"]
        faults = score["faults"]
        counts = [faults[k] + score["controls"][k] for k in ("abstained", "invalid", "missing")]
        mean = timing["mean_seconds"]
        fields = [names[trial["proposal_sha256"]], faults["wrong_feature"], faults["wrong_kind"], *counts,
                  timing["measured"], timing["missing"], "—" if mean is None else f"{mean:.2f}",
                  trial["cost_usd_per_job"]]
        rows.append(_row(fields))

    rows.extend(["", "Wrong stops take precedence over wrong classes on faulty sheets. "
                 "Abstentions, invalid replies and missing replies include controls. "
                 "Means exclude untimed attempts, so timeouts can make a slow method appear faster.",
                 "", "## Matched correctness", "",
                 "| Left | Right | Unit | Both | Left only | Right only | Neither |",
                 "| --- | --- | --- | --- | --- | --- | --- |"])
    for comparison in result["comparisons"]:
        for unit in ("faults", "controls", "pairs"):
            values = comparison[unit]
            fields = [names[comparison["left"]], names[comparison["right"]], unit,
                      values["both"], values["left_only"], values["right_only"], values["neither"]]
            rows.append(_row(fields))
    rows.extend(["", "The PDF checks use geometry. Models see pixels and stop coordinates. "
                 "This screen cannot authorize repair, select a provider or approve a map."])
    return "\n".join(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--pin", required=True)
    parser.add_argument("--trial", action="append", required=True, nargs=2, metavar=("FOLDER", "PROPOSAL_SHA256"))
    parser.add_argument("--markdown", action="store_true", help="Print the private comparison as tables")
    args = parser.parse_args()
    trials = [(Path(folder), proposal) for folder, proposal in args.trial]
    result = compare(args.dataset, args.pin, trials)
    print(markdown(result) if args.markdown else json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
