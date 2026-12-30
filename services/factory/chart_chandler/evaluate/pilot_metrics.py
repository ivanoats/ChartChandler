"""Descriptive S13 diagnostics on generated, balanced software controls only."""
from collections import Counter
from itertools import combinations, product
from math import ceil
from random import Random
from statistics import NormalDist, fmean, quantiles, variance

DIMENSIONS = ("geographic_integrity", "cartographic_craft",
              "aesthetic_quality", "communication_effectiveness")
BASELINE = "deterministic"
_FIELDS = {"brief", "family", "condition", "slot", "correct", "seconds",
           "confidence", "ratings", "preference"}
_RESAMPLES = 2000


def plan():
    """Provisional constants for exercising the calculations before a study exists."""
    return {
        "version": "s13-controls-1",
        "scope": "software controls only",
        "reviewer_input_pending": True,
        "primary": "accuracy",
        "difference": "comparison minus deterministic",
        "accuracy": {"unit": "proportion", "meaningful_change": 0.05,
                     "noninferiority_floor": -0.03, "equivalence": [-0.03, 0.03]},
        "seconds": {"unit": "seconds", "meaningful_change": -5,
                    "noninferiority_ceiling": 3, "equivalence": [-3, 3]},
        "families": 4, "briefs_per_family": 3, "slots": 4,
        "interval": {"method": "within-family percentile bootstrap of whole briefs",
                     "level": 0.95, "resamples": _RESAMPLES},
        "sensitivity": {"unit": "matched brief", "two_sided_alpha": 0.05,
                        "powers": [0.8, 0.9], "model": "balanced normal approximation"},
    }


def _check(valid, reason):
    if not valid:
        raise ValueError(reason)


def _grid(rows):
    _check(type(rows) in (list, tuple) and len(rows) in (48, 96), "Expected 48 or 96 control rows")
    grid, families, slots, conditions = {}, {}, set(), set()
    for row in rows:
        _check(type(row) is dict and set(row) == _FIELDS, "Invalid control fields")
        for key in ("brief", "family", "condition", "slot", "preference"):
            value = row[key]
            _check(type(value) is str and value and value.isprintable() and value.strip() == value,
                   "Invalid control identifier")
        brief, condition, slot = row["brief"], row["condition"], row["slot"]
        _check(condition not in ("tie", "none"), "Reserved preference category")
        _check(families.setdefault(brief, row["family"]) == row["family"], "Brief changed family")
        _check((brief, condition, slot) not in grid, "Duplicate control")
        _check(type(row["correct"]) is bool, "Expected Boolean task outcome")
        seconds = row["seconds"]
        _check(type(seconds) in (int, float) and 0 < seconds and seconds <= 1e150,
               "Invalid or unrepresentable elapsed time")
        ratings = row["ratings"]
        _check(type(ratings) is dict and set(ratings) == set(DIMENSIONS), "Incomplete rubric")
        _check(all(type(n) is int and 1 <= n <= 5 for n in (*ratings.values(), row["confidence"])),
               "Ratings and confidence must be integers from 1 to 5")
        slots.add(slot)
        conditions.add(condition)
        grid[brief, condition, slot] = row
    _check(sorted(Counter(families.values()).values()) == [3] * 4, "Unbalanced purpose families")
    _check(len(slots) == 4 and BASELINE in conditions and len(conditions) <= 2, "Invalid design")
    _check(set(grid) == set(product(families, conditions, slots)), "Unmatched controls")
    allowed = {"none"} if len(conditions) == 1 else {"tie", "none", *conditions}
    for brief, slot in product(families, slots):
        choices = {grid[brief, c, slot]["preference"] for c in conditions}
        _check(len(choices) == 1 and choices <= allowed, "Inconsistent or unknown preference")
    briefs = sorted(families, key=lambda b: (families[b], b))
    return {c: [[grid[b, c, s] for s in sorted(slots)] for b in briefs] for c in sorted(conditions)}


def _brief_samples(seed):
    # Four strata of three briefs. Every metric and arm uses the same draws.
    rng = Random(seed)
    return [[offset + rng.randrange(3) for offset in range(0, 12, 3) for _ in range(3)]
            for _ in range(_RESAMPLES)]


def _stats(values, samples):
    result = {"mean": fmean(values), "brief_variance": variance(values), "interval_95": None}
    # No observed within-family variation means resampling cannot estimate uncertainty.
    if any(len(set(values[i:i + 3])) > 1 for i in range(0, 12, 3)):
        means = [fmean(values[i] for i in draw) for draw in samples]
        cuts = quantiles(means, n=40, method="inclusive")
        result["interval_95"] = [cuts[0], cuts[-1]]
    return result


def _dimension(blocks, name, samples):
    scores = [[row["ratings"][name] for row in block] for block in blocks]
    gaps = [[abs(a - b) for a, b in combinations(block, 2)] for block in scores]
    exact = _stats([block.count(0) / 6 for block in gaps], samples)
    marginal = Counter(score for block in scores for score in block)
    chance = sum((n / 48) ** 2 for n in marginal.values())
    return {
        "rating_counts": {str(score): marginal[score] for score in range(1, 6)},
        "exact_agreement": exact,
        "mean_absolute_gap": _stats([fmean(block) for block in gaps], samples),
        "fleiss_kappa": (exact["mean"] - chance) / (1 - chance) if chance < 1 else None,
    }


def _sensitivity(deltas, protocol):
    config = protocol["sensitivity"]
    # Estimate pooled within-stratum variance for a balanced design with fixed family mix.
    residual = fmean(variance(deltas[i:i + 3]) for i in range(0, 12, 3))
    result = {"within_family_variance": residual, "illustrative_briefs": None}
    if residual:
        dist = NormalDist()
        critical = dist.inv_cdf(1 - config["two_sided_alpha"] / 2)
        effect = protocol["accuracy"]["meaningful_change"]
        result["illustrative_briefs"] = {
            str(power): 4 * ceil(residual * ((critical + dist.inv_cdf(power)) / effect) ** 2 / 4)
            for power in config["powers"]
        }
    return result


def summarize(rows, *, seed: int):
    """Analyze one generated baseline or one fully matched two-arm software test."""
    _check(type(seed) is int and seed >= 0, "Expected a nonnegative integer seed")
    arms = _grid(rows)
    samples = _brief_samples(seed)
    protocol = plan()
    report = {
        "mode": "synthetic_controls", "plan": protocol, "seed": seed,
        "counts": {"briefs": 12, "families": 4, "slots": 4, "rows": len(rows)},
        "conditions": {}, "paired": None, "study_sample_size": None,
        "superiority_claim": False, "human_participation": False,
    }
    metrics = {"accuracy": "correct", "seconds": "seconds", "confidence": "confidence"}
    means = {}
    for condition, blocks in arms.items():
        means[condition] = {
            metric: [fmean(row[key] for row in block) for block in blocks]
            for metric, key in metrics.items()
        }
        summary = {metric: _stats(values, samples) for metric, values in means[condition].items()}
        summary["dimensions"] = {name: _dimension(blocks, name, samples) for name in DIMENSIONS}
        report["conditions"][condition] = summary

    if len(arms) == 2:
        other, = arms.keys() - {BASELINE}
        deltas = {metric: [b - a for a, b in zip(means[BASELINE][metric], means[other][metric], strict=True)]
                  for metric in metrics}
        choices = [Counter(row["preference"] for row in block) for block in arms[BASELINE]]
        report["paired"] = {
            "comparison": other,
            "differences": {metric: _stats(values, samples) for metric, values in deltas.items()},
            "preferences": {
                choice: {"count": sum(block[choice] for block in choices),
                         "share": _stats([block[choice] / 4 for block in choices], samples)}
                for choice in (BASELINE, other, "tie", "none")
            },
            "accuracy_sensitivity": _sensitivity(deltas["accuracy"], protocol),
        }
    return report
