"""Agreement diagnostics for synthetic records using the original visual rubric.

No score, pairwise difference or agreement statistic here authorizes a map.
"""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import json
from random import Random
import re
from statistics import quantiles

from ..contracts import ROOT


VERSION = "rubric-1"
CONFIG_SHA256 = "535c19c792abeefdbf0c2e759544b9cbe3e9c28513204a70fce88944cbdd2d3b"
DIMENSIONS = (
    "visual_hierarchy", "figure_ground", "legibility_and_label_placement",
    "selection_and_generalization", "symbols_and_legend", "typography_composition_marginalia",
    "terrain_contrast", "edge_matching", "accessibility_and_audience_fit",
)
_FIELDS = {"candidate_sha256", "artifact_sha256", "rubric_version", "reviewer_id",
           "round", "scores", "not_applicable"}
_METRICS = ("exact_agreement", "mean_absolute_gap", "weighted_kappa")
_SINGLE = "reliability unmeasured"


def config():
    """Read a fresh copy. Threshold changes require an explicit version decision."""
    raw = (ROOT / "spec/rubric" / f"{VERSION}.json").read_bytes()
    if sha256(raw).hexdigest() != CONFIG_SHA256:
        raise ValueError("Changed visual rubric configuration")
    return json.loads(raw)


def validate_slot(reviewer_id, scoring_round):
    """Use the same pseudonym and SQLite round constraints on blanks and scores."""
    if type(reviewer_id) is not str or not re.fullmatch("[a-z0-9][a-z0-9_-]{0,63}", reviewer_id):
        raise ValueError("Invalid reviewer pseudonym")
    if type(scoring_round) is not int or not 1 <= scoring_round < 2**63:
        raise ValueError("Invalid scoring round")


def _validate(row, protocol):
    if type(row) is not dict or row.keys() != _FIELDS or row["rubric_version"] != VERSION:
        raise ValueError("Invalid rubric fields or version")
    for key in ("candidate_sha256", "artifact_sha256"):
        if type(row[key]) is not str or not re.fullmatch("[a-f0-9]{64}", row[key]):
            raise ValueError(f"Invalid {key}")
    validate_slot(row["reviewer_id"], row["round"])
    scores, omitted = row["scores"], row["not_applicable"]
    if (type(scores) is not dict or not scores or type(omitted) is not dict
            or scores.keys() & omitted.keys() or not (scores.keys() | omitted.keys()) <= set(DIMENSIONS)):
        raise ValueError("Invalid or overlapping dimensions")
    if any(type(n) is not int or str(n) not in protocol["scale"] for n in scores.values()):
        raise ValueError("Invalid ordinal score")
    for name, reason in omitted.items():
        if (not protocol["dimensions"][name]["not_applicable_when"]
                or type(reason) is not str or not any(c.isalnum() for c in reason)
                or reason.strip().casefold() in {"n/a", "na", "none", "tbd", "todo", "unknown"}):
            raise ValueError(f"Invalid applicability or missing reason for {name}")


def validate(row):
    """Allow missing observations, but never treat them as inapplicable."""
    _validate(row, config())


def _artifact(key, rows):
    candidate, artifact, number = key
    reviewers = sorted(rows)
    dimensions = {}
    for name in DIMENSIONS:
        scores = {r: rows[r]["scores"][name] for r in reviewers if name in rows[r]["scores"]}
        omitted = {r: rows[r]["not_applicable"][name] for r in reviewers if name in rows[r]["not_applicable"]}
        missing = sorted(rows.keys() - scores.keys() - omitted.keys())
        if missing or (scores and omitted) or len(set(scores.values())) > 1:
            status = "unresolved"
        elif not scores:
            status = "not applicable"
        else:
            status = _SINGLE if len(scores) == 1 else "agreement"
        dimensions[name] = dict(scores=scores, not_applicable=omitted, missing=missing, status=status)
    differences = []
    for a, b in combinations(reviewers, 2):
        left, right = rows[a]["scores"], rows[b]["scores"]
        steps = {name: abs(left[name] - right[name]) for name in DIMENSIONS if name in left and name in right}
        differences.append(dict(reviewers=[a, b], steps=steps))
    unresolved = any(d["status"] == "unresolved" for d in dimensions.values())
    status = _SINGLE if len(rows) == 1 else ("unresolved" if unresolved else "agreement")
    return dict(candidate_sha256=candidate, artifact_sha256=artifact, round=number, reviewers=reviewers,
                status=status, dimensions=dimensions, differences=differences)


def _estimates(observations):
    """Linear weighted kappa = 1 - observed gap / expected independent gap.

    The maximum gap of two cancels. Estimate each reviewer's marginal
    separately. Identical constant margins make the denominator zero.
    """
    n = len(observations)
    if not n:
        return None, None, None
    left = Counter(a for a, _ in observations)
    right = Counter(b for _, b in observations)
    chance = sum(abs(a - b) * ca * cb for a, ca in left.items() for b, cb in right.items())
    gap = sum(abs(a - b) for a, b in observations)
    return (sum(a == b for a, b in observations) / n, gap / n,
            1 - n * gap / chance if chance else None)


def _dimension(blocks, draws):
    observations = [pair for block in blocks for pair in block]
    result = {"count": len(observations)}
    # Keep all candidate bindings to the same artifact together in every draw.
    samples = []
    if len(set(observations)) > 1 and sum(bool(block) for block in blocks) > 1:
        samples = [_estimates([pair for i in draw for pair in blocks[i]]) for draw in draws]
    for i, (metric, estimate) in enumerate(zip(_METRICS, _estimates(observations), strict=True)):
        values = [sample[i] for sample in samples if sample[i] is not None]
        interval = None
        if estimate is not None and len(set(values)) > 1:
            cuts = quantiles(values, n=40, method="inclusive")
            interval = [cuts[0], cuts[-1]]
        result[metric] = dict(estimate=estimate, interval_95=interval, defined_draws=len(values))
    return result


def _pair(key, paired, seed, resamples):
    a, b, number = key
    # Sample complete artifacts, including all dimensions. Omitted and missing
    # dimensions contribute no numeric pair, even if one reviewer scored them.
    clusters = defaultdict(list)
    for left, right in paired:
        clusters[left["artifact_sha256"]].append((left["scores"], right["scores"]))
    rng = Random(seed)
    n = len(clusters)
    draws = [[rng.randrange(n) for _ in range(n)] for _ in range(resamples)] if n > 1 else []
    dimensions = {}
    for name in DIMENSIONS:
        blocks = [[(x[name], y[name]) for x, y in cluster if name in x and name in y]
                  for cluster in clusters.values()]
        dimensions[name] = _dimension(blocks, draws)
    return dict(reviewers=[a, b], round=number, distinct_artifacts=n, dimensions=dimensions)


def summarize(rows, *, seed=0):
    """Retain partial records and separate every fixed reviewer pair and round."""
    if type(seed) is not int or seed < 0:
        raise ValueError("Expected a nonnegative integer seed")
    protocol = config()
    groups = defaultdict(dict)
    for row in rows:
        _validate(row, protocol)
        key = row["candidate_sha256"], row["artifact_sha256"], row["round"]
        reviewer = row["reviewer_id"]
        if reviewer in groups[key]:
            raise ValueError("Duplicate reviewer for this candidate, artifact and round")
        groups[key][reviewer] = row
    artifacts = []
    pairs = defaultdict(list)
    for key, scores in sorted(groups.items()):
        artifacts.append(_artifact(key, scores))
        for a, b in combinations(sorted(scores), 2):
            pairs[a, b, key[2]].append((scores[a], scores[b]))
    method = protocol["agreement"]
    resamples = method["interval"]["resamples"]
    return dict(rubric_version=VERSION, config_sha256=CONFIG_SHA256, method=method, seed=seed,
                artifacts=artifacts, pairs=[_pair(k, v, seed, resamples) for k, v in sorted(pairs.items())])
