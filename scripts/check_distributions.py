"""Build both source archives and wheels offline. Run the installed core in isolation."""
from email.parser import BytesParser
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tomllib
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
ENV = dict(os.environ, UV_CACHE_DIR=os.environ.get("UV_CACHE_DIR", str(ROOT / ".uv-cache")))
ENV.pop("CHART_CHANDLER_RENDERER", None)
ENV.pop("PYTHONPATH", None)
EXPECTED_SKILLS = {"cartographic-" + topic for topic in
                   ("design", "typography", "terrain", "color", "critique", "preference")}


def run(*args, cwd=ROOT):
    subprocess.run(args, env=ENV, cwd=cwd, check=True)


def check_skill_archive(archive, project):
    """The sdist adds a single project directory above the wheel's resource paths."""
    if isinstance(archive, ZipFile):
        members = [(path, path) for path in archive.namelist()]
    else:
        members = [(path.partition("/")[2], path) for path in archive.getnames()]
    entries = [(path, member) for path, member in members if ".agents" in path.split("/")]
    prefix = "chart_chandler/resources/"
    expected = set()
    if project == "services/factory":
        expected.add(prefix + ".agents/skills/catalog.json")
        expected.update(prefix + f".agents/skills/{name}/SKILL.md" for name in EXPECTED_SKILLS)
    if sorted(path for path, _ in entries) != sorted(expected):
        raise RuntimeError(f"Unexpected skill paths in {project}: {entries}")
    for path, member in entries:
        if isinstance(archive, ZipFile):
            content = archive.read(member)
        else:
            content = archive.extractfile(member).read()
        if content != (ROOT / path.removeprefix(prefix)).read_bytes():
            raise RuntimeError(f"Changed skill contents in {project}: {path}")


def check_skill_catalog():
    from chart_chandler.skills import catalog
    guides = catalog()
    if {guide["name"] for guide in guides} != EXPECTED_SKILLS:
        raise RuntimeError("Installed skill catalog differs from the expected six guides")
    for name in EXPECTED_SKILLS:
        if not catalog(name)["markdown"]:
            raise RuntimeError(f"Empty installed guide for {name}")


def build(folder, project, license_id):
    run("uv", "build", "--offline", project, "--out-dir", folder)
    wheel, = folder.glob("*.whl")
    source, = folder.glob("*.tar.gz")
    license_text = (ROOT / project / "LICENSE").read_bytes()
    with tarfile.open(source) as archive:
        check_skill_archive(archive, project)
        files = {name.partition("/")[2]: name for name in archive.getnames()}
        if project == "services/factory":
            pin = archive.getmember(files[".python-version"])
            assert pin.isfile() and archive.extractfile(pin).read() == (ROOT / ".python-version").read_bytes()
        assert archive.extractfile(files["LICENSE"]).read() == license_text
        assert BytesParser().parsebytes(archive.extractfile(files["PKG-INFO"]).read())["License-Expression"] == license_id
    with ZipFile(wheel) as archive:
        check_skill_archive(archive, project)
        metadata, = [name for name in archive.namelist() if name.endswith(".dist-info/METADATA")]
        assert BytesParser().parsebytes(archive.read(metadata))["License-Expression"] == license_id
        assert archive.read(metadata.removesuffix("METADATA") + "licenses/LICENSE") == license_text
        for names in (set(files), set(archive.namelist())):
            if license_id == "Apache-2.0":
                assert license_text == (ROOT / "LICENSE").read_bytes()
                assert "chart_chandler/resources/spec/mapspec.schema.json" in names
                for version in ("v0.3", "v0.4"):
                    assert f"chart_chandler/resources/spec/{version}/run-manifest.schema.json" in names
                for protocol in ("agent-trials", "agent-streams"):
                    assert f"chart_chandler/resources/fixtures/oracles/{protocol}.json" in names
                assert not any("fixtures/oracles/s13" in name for name in names)
                assert "chart_chandler/resources/spec/v0.2/mapspec.overlay.json" in names
                catalog = json.loads((ROOT / "spec/atlas-catalog.json").read_bytes())
                assert all("chart_chandler/resources/fixtures/" + source["file"] in names
                           for source in catalog["sources"].values())
                assert not any("qgis_renderer/" in name or "adapters/" in name or
                               name.endswith(("/native.py", "/guide_native.py", "/guide_plates.py"))
                               for name in names)
            else:
                assert {"qgis_renderer/worker.py", "qgis_renderer/native.py", "qgis_renderer/guide_native.py",
                        "qgis_renderer/guide_plates.py", "qgis_renderer/larchwater/study.py"} <= names
                assert not any(name.startswith("chart_chandler/") for name in names)
    return wheel


def isolated_core(portable):
    # Executed with the new environment's interpreter and no source checkout on sys.path.
    from importlib.util import find_spec
    from chart_chandler.contracts import ROOT, WORKSPACE
    from chart_chandler.data.atlas import draft
    from chart_chandler.workflow import Factory

    for package in ("pymupdf", "fitz", "PyQt6", "qgis", "qgis_renderer"):
        assert find_spec(package) is None, package
    assert ROOT != WORKSPACE == Path.cwd()
    check_skill_catalog()
    print("Read the six packaged cartography skills without a source checkout")
    factory = Factory(WORKSPACE / "runs")
    from chart_chandler.intake import propose
    from chart_chandler.intake.bridge import drafts
    proposal = propose(json.loads((ROOT / "examples/intake/workshop.json").read_bytes()))
    _, web = drafts(proposal, version="0.2")
    web_entry = factory.store.create(web)
    grant = factory.authority.approve(web_entry["id"], web_entry["spec_sha256"], "TEST DOUBLE")
    for submit in (lambda: factory.enqueue(grant["id"]), lambda: factory.jobs.enqueue(web, grant)):
        try:
            submit()
        except ValueError as error:
            assert "source checkout" in str(error), error
        else:
            raise AssertionError("Installed worker accepted a browser-dependent job")
        assert factory.jobs.recent() == []
    entry = factory.store.create(draft("juniper-wash", "print"))
    if portable:
        assert factory.store.get(entry["id"])["spec"] == entry["spec"]
        print("Isolated core loaded the packaged atlas and registered its draft")
        return
    decision = factory.authority.approve(entry["id"], entry["spec_sha256"], "TEST DOUBLE")
    job = factory.enqueue(decision["id"])
    result = factory.work(job)
    assert result["state"] == "BLOCKED" and result["repairs"] == {"render": 1}, result
    report = json.loads(factory.jobs.artifact(job, "evaluate", "evaluation.json"))
    assert not report["accepted"]
    assert {row["id"]: row["verdict"] for row in report["checks"]} == {
        key: "unverified" if key in ("VIS-01", "RUN-01") else "pass"
        for key in entry["spec"]["acceptance_checks"]
    }, report
    print("Isolated atlas passed automated checks and stopped for review")


def main():
    import sys
    if not __debug__:
        raise RuntimeError("Distribution checks require assertions")
    args = sys.argv[1:]
    if args in (["--installed"], ["--installed", "--portable"]):
        isolated_core("--portable" in args)
        return
    if args not in ([], ["--portable"]):
        raise SystemExit("Usage: python scripts/check_distributions.py [--portable]")
    packages = tomllib.loads((ROOT / "services/factory/uv.lock").read_text())["package"]
    forbidden = {"mupdf", "pymupdf", "pymupdfb", "fitz", "chart-chandler-qgis", "qgis", "pyqt6"}
    assert not forbidden.intersection(pkg["name"] for pkg in packages)
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        core = build(work / "core", "services/factory", "Apache-2.0")
        adapter = build(work / "adapter", "adapters/qgis", "GPL-3.0-only")
        native = work / "native"
        run("uv", "venv", "--offline", native)
        run("uv", "pip", "install", "--offline", "--python", native / "bin/python", "--no-deps", adapter)
        capabilities = subprocess.check_output([native / "bin/chart-render", "--capabilities"],
                                               env=ENV, cwd=work)
        # Mac jobs declare no set. See docs/adr/071-linux-print-container.md.
        typefaces = {} if sys.platform == "darwin" else {"typefaces": "liberation-2.1.5"}
        expected = dict(protocol="map-batch-1", operations=["sheet", "plates", "study"], **typefaces)
        if json.loads(capabilities) != expected:
            raise RuntimeError(f"Unexpected adapter capabilities {capabilities!r}")

        ENV["UV_PROJECT_ENVIRONMENT"] = str(work / "env")
        run("uv", "sync", "--offline", "--frozen", "--no-dev", "--no-install-project",
            "--project", "services/factory")
        python = work / "env/bin/python"
        run("uv", "pip", "install", "--offline", "--python", python, "--no-deps", core)
        run("uv", "pip", "check", "--python", python)
        run(python, "-I", Path(__file__).resolve(), "--installed", *args, cwd=work)


if __name__ == "__main__":
    main()
