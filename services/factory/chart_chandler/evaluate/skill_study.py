"""A6. Private answer key and descriptive scores for a complete, pinned roster."""
from collections import Counter, defaultdict
from copy import deepcopy
from statistics import median

from ..contracts import digest
from .preference import _fields, _hex

_VERSION = "skill-study-1"
_CHOICES = ("left", "right", "equal", "neither", "unsure")
_ARMS = {"reading": ("single", None), "preference": ("left", "right")}

# Freeze the ordered stop centres separately from the renderer. North is up.
_STOPS = {
    "sorrel": "781338d95c6a2c4153ea2650af63dac310f3abaa7623b563055b1c3befb1797a",
    "tern": "26ecc45eb9b8b948dacfe594517fa0a40937e97aa75414da3ce7a40811056180",
    "topaz": "19236da376c58a7aca3575fb7ce24b3d26f2ed7c3da8e67b1c24c6b24481c864",
    "morrow": "b6d392ca0f3385e1f65ff15ea081fe7196237e3d6eb692e0ecbb9dd2e5244765",
}
_NORTH = "Which of these four stops is farthest north? Compare the stop symbols."
_TASKS = {
    "sorrel": dict(task=_NORTH, choices=["Sloe Farm", "Elm Bank", "Willow Inn", "Newbridge"], answer="Willow Inn"),
    "tern": dict(task=_NORTH, choices=["Gull Head", "Crab Pier", "Ibis Quay", "Saltern"], answer="Gull Head"),
    "topaz": dict(task="From Ox Pass, follow the route toward Sage Hut. Which stop comes next?",
                  choices=["Black Tor", "Moss Lodge", "Cairn Hollow", "East Fold"], answer="East Fold"),
    "morrow": dict(task="From Bell Dock, follow the route toward Pine Fort. Which stop comes next?",
                   choices=["Sawpit", "Rose Weir", "Tide Park", "Lock House"], answer="Rose Weir"),
}


def tasks(scenes):
    """Release questions only for the four original geographies."""
    if not isinstance(scenes, list) or len(scenes) != len(_STOPS):
        raise ValueError("Expected four study scenes")
    for scene in scenes:
        _fields(scene, "id", "stops")
        if not isinstance(scene["id"], str):
            raise ValueError("Invalid scene identifier")
    if {s["id"]: digest(s["stops"]) for s in scenes} != _STOPS:
        raise ValueError("Study geography changed")
    return deepcopy(_TASKS)


def _question(trial, mode):
    _fields(trial, "id", "case", "task", "choices", "answer", "guided", "identical")
    _hex(trial["id"], 24)
    if not isinstance(trial["case"], str) or trial["case"] not in _TASKS:
        raise ValueError("Unknown case")
    if trial["guided"] not in _ARMS[mode] or type(trial["identical"]) is not bool:
        raise ValueError("Invalid treatment")
    if mode == "preference":
        if (not isinstance(trial["task"], str) or not trial["task"].strip()
                or trial["choices"] != [] or trial["answer"] is not None):
            raise ValueError("Invalid preference question")
    else:
        expected = _TASKS[trial["case"]]
        options = trial["choices"]
        if (trial["task"] != expected["task"] or trial["answer"] != expected["answer"]
                or not isinstance(options, list) or not all(isinstance(c, str) for c in options)
                or sorted(options) != sorted(expected["choices"])):
            raise ValueError("Invalid reading question")


def _register_reader(roster, reader):
    """Check one reader's four tasks and within-reader balance."""
    _fields(reader, "study", "mode", "trials", "packet_sha256")
    _hex(reader["packet_sha256"])
    study, mode, trials = reader["study"], reader["mode"], reader["trials"]
    _hex(study, 24)
    if study in roster or mode not in ("reading", "preference") or not isinstance(trials, list) or len(trials) != 4:
        raise ValueError("Invalid or duplicate reader")
    for trial in trials:
        _question(trial, mode)
    if len({t["case"] for t in trials}) != 4 or sum(t["guided"] == _ARMS[mode][0] for t in trials) != 2:
        raise ValueError("Unbalanced reader")
    roster[study] = reader


def _roster(key):
    _fields(key, "version", "kind", "readers")
    if key["version"] != _VERSION or key["kind"] not in ("rehearsal", "recorded"):
        raise ValueError("Unknown study protocol")
    if not isinstance(key["readers"], list) or len(key["readers"]) != 16:
        raise ValueError("Expected two cohorts of eight")
    roster, prompts, identical = {}, {}, {}
    identifiers, schedule = set(), set()
    for reader in key["readers"]:
        _register_reader(roster, reader)
        mode = reader["mode"]
        for pos, trial in enumerate(reader["trials"]):
            case = trial["case"]
            identifiers.add(trial["id"])
            schedule.add((mode, pos, case, trial["guided"]))
            prompt = (trial["task"], trial["choices"])
            if (prompts.setdefault((mode, pos, case), prompt) != prompt
                    or identical.setdefault(case, trial["identical"]) != trial["identical"]):
                raise ValueError("Inconsistent matched trials")
    # 2 modes × 4 positions × 4 scenes × 2 assignments, exactly once each.
    if len(identifiers) != 64 or len(schedule) != 64:
        raise ValueError("Repeated trial or unbalanced schedule")
    return roster


def _answers(reader, answers):
    if not isinstance(answers, list) or len(answers) > 4:
        raise ValueError("Expected an ordered prefix of at most four answers")
    for row, trial in zip(answers, reader["trials"][:len(answers)], strict=True):
        _fields(row, "id", "choice", "ms")
        options = _CHOICES if reader["mode"] == "preference" else (*trial["choices"], "unsure")
        if row["id"] != trial["id"] or row["choice"] not in options:
            raise ValueError("Wrong trial, order or choice")
        if type(row["ms"]) is not int or not 0 <= row["ms"] <= 86_400_000:
            raise ValueError("Invalid active time")


def _arm(rows):
    correct = [a["ms"] for t, a in rows if a["choice"] == t["answer"]]
    unsure = sum(a["choice"] == "unsure" for _, a in rows)
    return dict(total=len(rows), correct=len(correct), unsure=unsure, incorrect=len(rows) - len(correct) - unsure,
                accuracy=len(correct) / len(rows), median_ms=median(a["ms"] for _, a in rows),
                median_correct_ms=median(correct) if correct else None)


def _reading(rows):
    guided = _arm([(t, a) for t, a in rows if t["guided"]])
    control = _arm([(t, a) for t, a in rows if not t["guided"]])
    return dict(guided=guided, control=control, accuracy_difference=guided["accuracy"] - control["accuracy"],
                median_ms_difference=guided["median_ms"] - control["median_ms"])


def _preference(rows):
    counts = Counter(a["choice"] for _, a in rows)
    same = Counter(a["choice"] for t, a in rows if t["identical"])
    votes = [a["choice"] == t["guided"] for t, a in rows if not t["identical"] and a["choice"] in ("left", "right")]
    return dict(total=len(rows), **{c: counts[c] for c in _CHOICES}, decisive=len(votes),
                guided=sum(votes), control=len(votes) - sum(votes),
                guided_share_of_decisive=sum(votes) / len(votes) if votes else None,
                identical_pairs={c: same[c] for c in _CHOICES}, median_pair_ms=median(a["ms"] for _, a in rows))


def _summarize(roster, responses, mode):
    summarize = _reading if mode == "reading" else _preference
    rows, cases, readers = [], defaultdict(list), {}
    for study, reader in roster.items():
        if reader["mode"] == mode:
            answers = list(zip(reader["trials"], responses[study], strict=True))
            readers[study] = summarize(answers)
            rows.extend(answers)
            for trial, answer in answers:
                cases[trial["case"]].append((trial, answer))
    by_case = {case: dict(identical=items[0][0]["identical"], **summarize(items))
               for case, items in cases.items()}
    result = dict(overall=summarize(rows), by_reader=readers, by_case=by_case)
    if mode == "reading":
        distinct = [(trial, answer) for trial, answer in rows if not trial["identical"]]
        result["overall_nonidentical"] = _reading(distinct) if distinct else None
    return result


def score(key, responses):
    """Call only after verifying the private roster and exact packet bytes against the receipt."""
    roster = _roster(key)
    if not isinstance(responses, list):
        raise ValueError("Expected a list of response files")
    files = {}
    for response in responses:
        _fields(response, "version", "study", "answers", "packet_sha256")
        _hex(response["packet_sha256"])
        study = response["study"]
        _hex(study, 24)
        if response["version"] != _VERSION or study not in roster or study in files:
            raise ValueError("Foreign or duplicate response")
        if response["packet_sha256"] != roster[study]["packet_sha256"]:
            raise ValueError("Response does not match the assigned packet")
        _answers(roster[study], response["answers"])
        files[study] = response["answers"]
    answered = sum(map(len, files.values()))
    report = dict(version=_VERSION, kind=key["kind"], advisory_only=True, complete=answered == 64,
                  slots=16, submitted=len(files), finished=sum(len(rows) == 4 for rows in files.values()),
                  answered=answered, total=64)
    if report["complete"]:
        report.update(reading=_summarize(roster, files, "reading"), preference=_summarize(roster, files, "preference"),
                      limitations=[
                          "Descriptive only. Slots do not prove distinct people. Rehearsals cannot show skill benefit.",
                          "Reading differences are guided minus control. Unsure counts against accuracy.",
                          "Reading overall includes identical maps. The overall_nonidentical summary omits those cases.",
                          "Identical maps have no treatment difference even when reading scores vary.",
                          "Active time is approximate. Pair time cannot measure single-map reading speed.",
                          "Identical pairs check side bias. They count in raw choices but never in decisive votes.",
                          "Each slot groups four tasks. Results cannot justify a population claim, approval or deployment.",
                      ])
    return report
