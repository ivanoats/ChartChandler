"""Blind two independent readers to the answer key when coding free-form observations."""
import argparse
import json
from pathlib import Path

from chart_chandler.agents import fields
from chart_chandler.contracts import ContractValidator, digest
from chart_chandler.evaluate.holdout_score import _index
from chart_chandler.evaluate.judgment_score import KINDS

if __package__:
    from scripts.critic_holdout import read
else:
    from critic_holdout import read


SCHEMA = fields(verdict=dict(enum=["clear", "concern", "abstain"]),
                feature=dict(type=["string", "null"], minLength=1, maxLength=100, pattern=r"\S"),
                observation=dict(type="string", minLength=1, maxLength=500, pattern=r"\S"))
VALID = ContractValidator(SCHEMA)


def _valid(reply):
    return VALID.is_valid(reply) and (reply["verdict"] == "concern" or reply["feature"] is None)


def mask(records):
    """Expose only the volunteered concerns. Each token binds the packet and exact reply."""
    items = _index(records, {"id", "sha256", "reply"})
    notes = []
    for item in items.values():
        reply = item["reply"]
        if _valid(reply) and reply["verdict"] == "concern":
            notes.append(dict(id=digest(item), feature=reply["feature"], observation=reply["observation"]))
    return sorted(notes, key=lambda note: note["id"])


def _codes(notes, codes):
    index = _index(codes, {"id", "kind"})
    if index.keys() != {note["id"] for note in notes}:
        raise ValueError("Code every masked concern exactly once")
    if any(row["kind"] not in (*KINDS, "other") for row in codes):
        raise ValueError("Unknown observation category")
    return {key: row["kind"] for key, row in index.items()}


def combine(records, first, second):
    """Never infer a place from prose. Disagreement earns no diagnostic credit."""
    notes = mask(records)
    left, right = _codes(notes, first), _codes(notes, second)
    differences = sorted(token for token in left if left[token] != right[token])
    answers = []
    for item in records:
        reply = item["reply"]
        answer = dict(id=item["id"], sha256=item["sha256"], verdict=None, feature=None, kind=None)
        if _valid(reply):
            answer.update(verdict=reply["verdict"], feature=reply["feature"])
            if reply["verdict"] == "concern":
                token = digest(item)
                answer["kind"] = "unresolved" if token in differences else left[token]
        answers.append(answer)
    return dict(answers=answers, concerns=len(notes), disagreements=differences,
                records_sha256=digest(records), codes_sha256=[digest(first), digest(second)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records", type=Path)
    parser.add_argument("--combine", type=Path, nargs=2, metavar=("FIRST", "SECOND"))
    args = parser.parse_args()
    records = read(args.records)
    if args.combine and args.combine[0].samefile(args.combine[1]):
        parser.error("Provide separate coding files")
    result = combine(records, *map(read, args.combine)) if args.combine else mask(records)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
