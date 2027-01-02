"""Local file protocol for a separately installed, trusted map renderer."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

PROTOCOL = "map-batch-1"


def _environment():
    return {"HOME": str(Path.home()), "PATH": "/usr/bin:/bin", "PYTHONNOUSERSITE": "1"}


def _read(path):
    if (path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1
            or path.stat().st_size > 65536):
        raise ValueError("Unsafe renderer result")
    return json.loads(path.read_bytes())


def _query(operation):
    selected = os.environ.get("CHART_CHANDLER_RENDERER")
    if selected is not None and not Path(selected).is_absolute():
        raise ValueError("CHART_CHANDLER_RENDERER must be an absolute executable path")
    executable = selected or shutil.which("chart-render")
    if not executable or not Path(executable).is_file() or not os.access(executable, os.X_OK):
        raise FileNotFoundError("Install chart-render or set CHART_CHANDLER_RENDERER")
    path = Path(executable).absolute()
    with tempfile.TemporaryDirectory() as folder:
        response = Path(folder) / "capabilities.json"
        with response.open("xb") as output:
            subprocess.run([path, "--capabilities"], env=_environment(), cwd=folder, timeout=5,
                           stdin=subprocess.DEVNULL, stdout=output, check=True)
        capabilities = _read(response)
    if (not isinstance(capabilities, dict) or capabilities.get("protocol") != PROTOCOL
            or not isinstance(capabilities.get("operations"), list)
            or operation not in capabilities["operations"]):
        raise ValueError(f"Renderer does not support {PROTOCOL} {operation}")
    return path, capabilities


def renderer(operation):
    """Check compatibility before starting work. Only operator configuration selects code."""
    return _query(operation)[0]


def typefaces(operation):
    """The font set the selected renderer declares. None means the original Mac pair."""
    try:
        return _query(operation)[1].get("typefaces")
    except FileNotFoundError:
        return None  # The render stage reports the missing program.


def run_batch(executable, work, job, required, *, wait_process=None, timeout=120):
    """Use a fresh caller-owned workspace. Never trust a result to select paths for publication."""
    if (work / "result.json").exists() or (work / "artifacts").exists():
        raise ValueError("Expected a fresh render directory")
    with (work / "job.json").open("x") as request:
        json.dump(dict(job, protocol=PROTOCOL), request, allow_nan=False)
    with tempfile.TemporaryFile() as log:
        with subprocess.Popen([executable, "job.json"], cwd=work, env=_environment(),
                              stdin=subprocess.DEVNULL, stdout=log, stderr=log) as proc:
            try:
                code = wait_process(proc) if wait_process else proc.wait(timeout=timeout)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        if code:
            log.seek(max(0, log.tell() - 1500))
            raise RuntimeError(f"Renderer exited {code}: {log.read().decode(errors='replace')}")
    result = _read(work / "result.json")
    artifacts = work / "artifacts"
    if (not isinstance(result, dict) or result.get("protocol") != PROTOCOL
            or result.get("operation") != job["operation"]
            or artifacts.is_symlink() or not artifacts.is_dir()):
        raise ValueError("Unexpected renderer response")
    names = []
    for path in artifacts.iterdir():
        if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError("Unsafe renderer artifact")
        names.append(path.name)
    if result.get("files") != sorted(names) or not set(required).issubset(names):
        raise ValueError("Missing or undeclared renderer artifacts")
    versions = result.get("versions")
    if not isinstance(versions, dict) or not versions or not all(
            key and isinstance(value, str) and value for key, value in versions.items()):
        raise ValueError("Missing renderer versions")
    return artifacts, versions
