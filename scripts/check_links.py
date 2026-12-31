"""Check that relative links and heading anchors in tracked Markdown resolve to files in the repository."""
from functools import cache
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
REFERENCE = re.compile(r"^ {0,3}\[(?!\^)[^\]]+\]:\s*<?([^\s>]+)")
FENCE = re.compile(r"^\s*(```|~~~).*?^\s*\1\s*$", re.M | re.S)
EXTERNAL = re.compile(r"[a-z][a-z0-9+.-]*:", re.I)


@cache
def anchors(path):
    seen, found = {}, set()
    text = FENCE.sub("", path.read_text())
    for title in re.findall(r"^#{1,6}\s+(.+?)\s*#*$", text, re.M):
        title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", title)
        slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
        count = seen[slug] = seen.get(slug, -1) + 1
        found.add(f"{slug}-{count}" if count else slug)
    return found | set(re.findall(r"<a (?:id|name)=\"([^\"]+)\"", text))


def problems(root, tracked):
    """Yield every link that a fresh clone cannot follow."""
    root = root.resolve()
    files = {(root / name).resolve() for name in tracked}
    folders = {parent for path in files for parent in path.parents if parent.is_relative_to(root)}
    for name in sorted(tracked):
        if not name.endswith(".md"):
            continue
        source = root / name
        text = FENCE.sub(lambda m: "\n" * m[0].count("\n"), source.read_text())
        for number, line in enumerate(text.splitlines(), 1):
            plain = re.sub(r"`[^`]*`", "", line)
            for target in LINK.findall(plain) + REFERENCE.findall(plain):
                if EXTERNAL.match(target):
                    continue
                file, _, anchor = unquote(target).partition("#")
                path = (source.parent / file).resolve() if file else source.resolve()
                if path not in files and path not in folders:
                    yield f"{name}:{number}: {target} is not in the repository"
                elif anchor and path.suffix == ".md" and anchor not in anchors(path):
                    yield f"{name}:{number}: {target} has no such heading"


def main():
    listed = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT, text=True)
    found = list(problems(ROOT, [name for name in listed.split("\0") if name]))
    print("\n".join(found) or "Every relative Markdown link resolves.")
    sys.exit(bool(found))


if __name__ == "__main__":
    main()
