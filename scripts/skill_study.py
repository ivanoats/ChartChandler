"""Plan matched design selections and prepare, verify or score a local blind study."""
import argparse
from base64 import b64encode
import json
from pathlib import Path
import re
import secrets

from chart_chandler import skills
from chart_chandler.evaluate import skill_study as evaluator
from chart_chandler.hashing import canonical, digest, digest_bytes
from chart_chandler.renderers.print import skill_maps

if __package__:
    from scripts import preference, skill_reader
else:
    import preference
    import skill_reader

VERSION = "skill-study-1"
GUIDES = ("cartographic-design", "cartographic-typography", "cartographic-color", "cartographic-terrain")
ROLES = ("control", "guided")
RNG = secrets.SystemRandom()
# Four Williams orders balance the preceding case as well as the display position.
ORDERS = ((0, 1, 3, 2), (1, 2, 0, 3), (2, 3, 1, 0), (3, 0, 2, 1))
_IDENTIFIER = r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}"
_LIMIT = 1_000_000


def _id():
    return secrets.token_hex(12)


def _write(folder, record, files):
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    paths = list(files)
    RNG.shuffle(paths)
    for path in paths:
        destination = folder / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(files[path])
    record["files"] = {path: digest_bytes(content) for path, content in files.items()}
    raw = canonical(record) + b"\n"
    (folder / "private.json").write_bytes(raw)
    return dict(version=VERSION, stage=record["stage"], kind=record["kind"], sha256=digest_bytes(raw))


def _open(folder, pin, stage):
    raw = preference._read(folder / "private.json", _LIMIT)
    if digest_bytes(raw) != pin:
        raise ValueError("Use the original receipt for this folder")
    record = preference._decode(raw)
    if record["version"] != VERSION or record["stage"] != stage:
        raise ValueError("Unexpected protocol or stage")
    # Read only files in the pinned inventory. Keep verified bytes for preparation.
    files = {}
    root = folder.resolve()
    for name, expected in record["files"].items():
        path = folder / name
        if path.resolve() != root / name or not path.resolve().is_relative_to(root):
            raise ValueError("Unexpected file location")
        data = preference._read(path, 32_000_000)
        if digest_bytes(data) != expected:
            raise ValueError("Study material changed after preparation")
        files[name] = data
    for parent in {Path(name).parent for name in files}:
        if any(path.relative_to(root).as_posix() not in files for path in (root / parent).iterdir()):
            raise ValueError("Unexpected file in a handoff folder")
    return record, files


def _images(scene):
    images = [preference._sheet(skill_maps.render(scene, style)) for style in range(3)]
    if len({size for size, _ in images}) != 1 or len({raw for _, raw in images}) != 3:
        raise ValueError("Need three distinct, equally sized alternatives")
    RNG.shuffle(images)
    return {letter: raw for letter, (_, raw) in zip("ABC", images, strict=True)}


def plan(folder, guides, selector=None, settings=None):
    """Freeze the design offers before selection. No reader or selector is invoked."""
    if not guides or len(set(guides)) != len(guides) or not set(guides) <= set(GUIDES):
        raise ValueError("Choose distinct design guides")
    if (selector is not None or settings is not None) and (
        not re.fullmatch(_IDENTIFIER, selector or "") or not re.fullmatch("[0-9a-f]{64}", settings or "")
    ):
        raise ValueError("Supply a selector revision and settings SHA-256 together")
    kind = "recorded" if selector else "rehearsal"
    advice = [skills.catalog(name) for name in guides]
    scenes = skill_maps.scenes()
    questions = evaluator.tasks(scenes)
    files, kits = {}, {}
    for scene in scenes:
        case = scene["id"]
        options = _images(scene)
        question = questions[case]
        prompt = dict(
            batch=_id(),
            instructions="Choose one map for a first-time walker on a desktop screen. "
                         "Use only these materials. Return just A, B or C. Do not answer the map question.",
            task=question["task"], choices=sorted(question["choices"]),
            images={f"{letter}.png": digest_bytes(raw) for letter, raw in options.items()},
        )
        kits[case] = {}
        for role in ROLES:
            token = _id()
            request = dict(prompt, guides=advice if role == "guided" else [])
            raw = canonical(request) + b"\n"
            kits[case][role] = dict(folder=token, request=digest_bytes(raw))
            files[f"selectors/{token}/brief.json"] = raw
            for letter, image in options.items():
                files[f"selectors/{token}/{letter}.png"] = image
    queue = [kit["folder"] for pair in kits.values() for kit in pair.values()]
    RNG.shuffle(queue)
    record = dict(version=VERSION, stage="plan", kind=kind, kits=kits, questions=questions,
                  guides=[{k: v for k, v in item.items() if k != "markdown"} for item in advice],
                  selector=selector, settings_sha256=settings, queue=queue)
    return _write(folder, record, files)


def _picks(plan_record, selections):
    kits = plan_record["kits"]
    if plan_record["kind"] == "rehearsal":
        if selections is not None:
            raise ValueError("Rehearsals never take recorded selections")
        # Dummy wiring only. Include one identical pair to exercise the negative control.
        return {case: dict(control="A", guided="A" if i == 0 else "BC"[i % 2])
                for i, case in enumerate(kits)}
    if not isinstance(selections, list) or len(selections) != 2 * len(kits):
        raise ValueError("Supply one record for each selection")
    seen, picks = set(), {}
    fields = {"request", "choice", "session", "selector", "settings_sha256"}
    for row in selections:
        if not isinstance(row, dict) or row.keys() != fields or not all(isinstance(v, str) for v in row.values()):
            raise ValueError("Invalid selection fields")
        if (row["request"] in picks or row["session"] in seen or not re.fullmatch(_IDENTIFIER, row["session"])
                or row["choice"] not in ("A", "B", "C") or row["selector"] != plan_record["selector"]
                or row["settings_sha256"] != plan_record["settings_sha256"]):
            raise ValueError("Repeated session or inconsistent selection")
        picks[row["request"]] = row["choice"]
        seen.add(row["session"])
    if set(picks) != {kit["request"] for pair in kits.values() for kit in pair.values()}:
        raise ValueError("Selections do not match the pinned requests")
    return {case: {role: picks[kit["request"]] for role, kit in pair.items()} for case, pair in kits.items()}


def _schedule(questions):
    cases = list(questions)
    RNG.shuffle(cases)
    for order in ORDERS:
        # Match option positions between complementary assignments at this position.
        rows = []
        for index in order:
            case = cases[index]
            choices = list(questions[case]["choices"])
            RNG.shuffle(choices)
            rows.append((case, choices))
        sides = [True, True, False, False]
        RNG.shuffle(sides)
        for flip in (False, True):
            yield [(case, options, side ^ flip) for (case, options), side in zip(rows, sides, strict=True)]


def _trial(question, case, options, guided, pair, mode):
    identical = pair["guided"] == pair["control"]
    if mode == "reading":
        images = [pair["guided" if guided else "control"]]
        task = question["task"]
        position = "single" if guided else None
        answer = question["answer"]
    else:
        images = [pair["guided"], pair["control"]]
        if not guided:
            images.reverse()
        task = question["task"] + " (" + ", ".join(options) + ")"
        options, answer = [], None
        position = "left" if guided else "right"
    common = dict(id=_id(), task=task, choices=options)
    private = dict(common, case=case, answer=answer, guided=position, identical=identical)
    return private, dict(common, images=images)


def _document(packet):
    raw = skill_reader.render(packet)
    tag = b'<script id="packet" type="application/json">'
    if raw.count(tag) != 1 or preference._decode(raw.partition(tag)[2].partition(b"</script>")[0]) != packet:
        raise ValueError("Reader differs from the assignment")
    return raw


def prepare(folder, pin, output, selections=None):
    plan_record, files = _open(folder, pin, "plan")
    picks = _picks(plan_record, selections)
    pairs, chosen = {}, {}
    for case, kits in plan_record["kits"].items():
        paths = {role: f"selectors/{kit['folder']}/{picks[case][role]}.png" for role, kit in kits.items()}
        pairs[case] = {role: b64encode(files[path]).decode("ascii") for role, path in paths.items()}
        chosen[case] = {role: plan_record["files"][path] for role, path in paths.items()}

    readers, documents = [], {}
    for mode in ("reading", "preference"):
        for assignment in _schedule(plan_record["questions"]):
            common = dict(study=_id(), mode=mode)
            trials, cards = [], []
            for case, options, guided in assignment:
                private, card = _trial(plan_record["questions"][case], case, options, guided, pairs[case], mode)
                trials.append(private)
                cards.append(card)
            readers.append(dict(common, trials=trials))
            documents[f"readers/{common['study']}/Reader.html"] = _document(dict(common, version=VERSION, trials=cards))
    RNG.shuffle(readers)
    key = dict(version=VERSION, kind=plan_record["kind"], readers=readers)
    evaluator.score(key, [])
    study = dict(version=VERSION, stage="study", kind=key["kind"], plan_sha256=pin, key=key,
                 selections=selections, chosen=chosen, guides=plan_record["guides"])
    return _write(output, study, documents)


def inspect_study(folder, pin, responses=None):
    study, _ = _open(folder, pin, "study")
    key = study["key"]
    if responses is None:
        return dict(version=VERSION, kind=key["kind"], sha256=pin, queue=[r["study"] for r in key["readers"]],
                    files=study["files"])
    report = evaluator.score(key, responses)
    report["study_sha256"] = pin
    report["responses_sha256"] = sorted(digest(response) for response in responses)
    if report["complete"]:
        report.update(plan_sha256=study["plan_sha256"], guides=study["guides"], chosen=study["chosen"])
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="command")
    freeze = sub.add_parser("plan")
    freeze.add_argument("output", type=Path)
    freeze.add_argument("--guide", action="append", choices=GUIDES)
    freeze.add_argument("--selector")
    freeze.add_argument("--settings-sha256")
    for action in ("verify-plan", "prepare", "verify", "score"):
        command = sub.add_parser(action)
        command.add_argument("folder", type=Path)
        command.add_argument("--sha256", required=True)
        if action == "prepare":
            command.add_argument("--output", type=Path, required=True)
            command.add_argument("--selections", type=Path)
        if action == "score":
            command.add_argument("responses", nargs="+", type=Path)
    args = parser.parse_args(argv)
    if args.command == "plan":
        result = plan(args.output, args.guide or GUIDES, args.selector, args.settings_sha256)
    elif args.command == "verify-plan":
        record, _ = _open(args.folder, args.sha256, "plan")
        result = dict(kind=record["kind"], selector=record["selector"], settings_sha256=record["settings_sha256"],
                      queue=[dict(folder=token, request=record["files"][f"selectors/{token}/brief.json"])
                             for token in record["queue"]])
    elif args.command == "prepare":
        selections = preference._decode(preference._read(args.selections, _LIMIT)) if args.selections else None
        result = prepare(args.folder, args.sha256, args.output, selections)
    else:
        responses = None
        if args.command == "score":
            responses = [preference._decode(preference._read(path, _LIMIT)) for path in args.responses]
        result = inspect_study(args.folder, args.sha256, responses)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
