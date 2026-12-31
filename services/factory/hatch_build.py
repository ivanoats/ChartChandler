"""Include only the synthetic inputs, templates and checks used by the factory."""
import json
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
            "assets/fonts/liberation/LICENSE",
            "assets/fonts/liberation/LiberationSans-Bold.ttf",
            "assets/fonts/liberation/LiberationSans-Regular.ttf",
            "assets/fonts/liberation/LiberationSerif-Regular.ttf",
            "fixtures/fictional.geojson",
            "fixtures/synthetic-geometry.json",
            "fixtures/larchwater.zip",
            "fixtures/oracles/synthetic.json",
            "apps/map-export/atlas.html",
            "apps/map-export/guide.html",
            "apps/map-export/guide-labels.css",
            "apps/map-export/guide-labels.js",
            "tests/acceptance/atlas.mjs",
            "tests/acceptance/guide.mjs",
            "tests/acceptance/web.mjs",
        ]
        schema = json.loads((repo / "spec/intake/requirements.schema.json").read_bytes())
        sources = schema["properties"]["geography"]["oneOf"][0]["properties"]["source"]["enum"]
        paths.extend(f"fixtures/{slug}.geojson" for slug in sources)
        for pattern in ("spec/**/*.json", "examples/**/*.json"):
            paths.extend(path.relative_to(repo).as_posix() for path in repo.glob(pattern))
        for relative in paths:
            build_data["force_include"][str(repo / relative)] = "chart_chandler/resources/" + relative
