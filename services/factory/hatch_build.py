"""Include only the synthetic inputs, templates and checks used by the factory."""
import json
import re
from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class Resources(BuildHookInterface):
    def initialize(self, version, build_data):
        # The source archive already contains the inputs at their installed location.
        if (Path(self.root) / "chart_chandler/resources").is_dir():
            return
        repo = Path(self.root).resolve().parents[1]
        paths = [
            "LICENSE",
            ".agents/skills/catalog.json",
            "assets/fonts/liberation/LICENSE",
            "assets/fonts/liberation/LiberationSans-Bold.ttf",
            "assets/fonts/liberation/LiberationSans-Regular.ttf",
            "assets/fonts/liberation/LiberationSerif-Bold.ttf",
            "assets/fonts/liberation/LiberationSerif-Italic.ttf",
            "assets/fonts/liberation/LiberationSerif-Regular.ttf",
            "fixtures/fictional.geojson",
            "fixtures/synthetic-geometry.json",
            "fixtures/larchwater.zip",
            "fixtures/oracles/synthetic.json",
            "fixtures/oracles/agent-trials.json",
            "fixtures/oracles/agent-streams.json",
            "apps/map-export/atlas.html",
            "apps/map-export/guide.html",
            "apps/map-export/guide-labels.css",
            "apps/map-export/guide-labels.js",
            "tests/acceptance/atlas.mjs",
            "tests/acceptance/guide.mjs",
            "tests/acceptance/web.mjs",
        ]
        # Package reviewed entry points only. Never sweep up a developer's other skills.
        index = repo / ".agents/skills/catalog.json"
        if index.resolve(strict=True) != index or not index.is_file():
            raise ValueError("Expected a regular skill catalog")
        for name in json.loads(index.read_bytes()):
            if not re.fullmatch(r"cartographic-[a-z]+", name):
                raise ValueError("Invalid cartography skill name")
            relative = f".agents/skills/{name}/SKILL.md"
            if (repo / relative).resolve(strict=True) != repo / relative or not (repo / relative).is_file():
                raise ValueError("Expected a regular skill file")
            paths.append(relative)
        catalog = json.loads((repo / "spec/atlas-catalog.json").read_bytes())
        for slug, item in catalog["sources"].items():
            if not re.fullmatch(r"[a-z][a-z0-9-]*", slug) or item["file"] != f"{slug}.geojson":
                raise ValueError("Invalid catalog filename")
            paths.append("fixtures/" + item["file"])
        for pattern in ("spec/**/*.json", "examples/**/*.json"):
            paths.extend(path.relative_to(repo).as_posix() for path in repo.glob(pattern))
        for relative in paths:
            build_data["force_include"][str(repo / relative)] = "chart_chandler/resources/" + relative
