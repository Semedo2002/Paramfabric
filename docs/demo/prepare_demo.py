"""Gets everything ready to record the 70 second demo, see SCRIPT.md.

Copies demo_workspace to a clean folder, sets up a small git repo with the bad pull request,
imports the wing, sets up the CFD case, then opens the Studio in its own window.

    python docs/demo/prepare_demo.py              # full setup with a timed rehearsal, about 2 minutes
    python docs/demo/prepare_demo.py --skip-rehearsal
    python docs/demo/prepare_demo.py --scale 1.5  # bigger interface for a small recording area

Leave it running while you record. Ctrl+C stops the Studio.
"""
import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "demo_workspace"
MARKER = ".paramfabric-demo"
PR_BRANCH = "pr/wing-area-units"
CFD_BUDGET_SECONDS = 25
REHEARSAL_LIMIT_SECONDS = 240
SCRIPT_LENGTHS = (800, 900)  # the wing_length values saved in params.yaml in SCRIPT.md


class Studio:
    def __init__(self, workspace):
        handle, name = tempfile.mkstemp(prefix="pf-demo-", suffix=".log")
        os.close(handle)
        self.log_path = Path(name)
        self.log = open(self.log_path, "w", encoding="utf-8")
        self.process = subprocess.Popen(
            [sys.executable, "-m", "paramfabric.desktop", "--no-window", "--fabric", "params.yaml"],
            cwd=workspace, stdout=self.log, stderr=subprocess.STDOUT,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        self.url = self._wait_for_url()
        self.base, self.token = re.match(r"(https?://[^/]+)/studio#token=(.+)", self.url).groups()

    def _wait_for_url(self):
        for _ in range(240):
            found = re.search(r"https?://\S+/studio#token=\S+", self.log_path.read_text(encoding="utf-8"))
            if found:
                return found.group(0)
            if self.process.poll() is not None:
                break
            time.sleep(0.5)
        sys.exit("The Studio did not start:\n" + self.log_path.read_text(encoding="utf-8"))

    def api(self, path, body=None):
        request = urllib.request.Request(
            self.base + path,
            data=None if body is None else json.dumps(body).encode(),
            method="GET" if body is None else "POST",
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            sys.exit(f"{path} failed: {error.code} {error.read()[:300].decode(errors='replace')}")

    def set_values(self, **values):
        fabric = self.api("/api/local/fabric")
        for parameter in fabric["parameters"]:
            if parameter["name"] in values:
                parameter["value"] = values[parameter["name"]]
        self.api("/api/local/fabric", fabric)

    def stop(self):
        if os.name == "nt":  # python.exe in a venv is a launcher, so the server is its child
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.process.pid)], capture_output=True)
        else:
            self.process.terminate()
        try:
            self.process.wait(10)
        except subprocess.TimeoutExpired:
            self.process.kill()
        self.log.close()
        try:
            self.log_path.unlink(missing_ok=True)
        except PermissionError:
            pass


def git(workspace, *args):
    subprocess.run(["git", "-c", "user.name=Paramfabric Demo", "-c", "user.email=demo@example.com", *args],
                   cwd=workspace, check=True, capture_output=True)


def reset_workspace(workspace):
    if workspace.exists():
        if not (workspace / MARKER).exists():
            sys.exit(f"{workspace} exists and isn't a demo workspace, so I'm not touching it. Pick another --workspace.")
        shutil.rmtree(workspace, onerror=lambda func, path, _: (os.chmod(path, 0o700), func(path)))
    shutil.copytree(TEMPLATE, workspace)
    (workspace / MARKER).write_text("Created by prepare_demo.py. Safe to delete.\n", encoding="utf-8")
    (workspace / ".gitignore").write_text(".paramfabric/\n.paramfabric-demo\n", encoding="utf-8")


def create_pull_request(workspace):
    """main is healthy. The branch declares wing_area in metres, which can't be right for span x chord."""
    git(workspace, "init", "-q", "-b", "main")
    git(workspace, "add", "-A")
    git(workspace, "commit", "-q", "-m", "Baseline drone wing")
    git(workspace, "checkout", "-q", "-b", PR_BRANCH)
    fabric = workspace / "params.yaml"
    text = fabric.read_text(encoding="utf-8")
    assert "unit: m**2" in text
    fabric.write_text(text.replace("unit: m**2", "unit: m"), encoding="utf-8")
    git(workspace, "commit", "-q", "-am", "Tidy up wing area units")
    git(workspace, "checkout", "-q", "main")


def seed_case(studio, workspace):
    """Import, bind and configure, so the recording starts on a ready wing and not on 20 seconds of loading."""
    step = workspace / "drone_wing.step"
    result = studio.api("/api/workbench/geometry/import", {
        "filename": step.name,
        "content_base64": base64.b64encode(step.read_bytes()).decode(),
        "associate": False,
    })
    model = result["model"]
    body = f"{model['id']}/{model['bodies'][0]['id']}"
    # gmsh labels the part after its STEP translator, which looks bad on camera
    studio.api("/api/workbench/rename", {"kind": "model", "id": model["id"], "name": "Drone wing"})
    studio.api("/api/workbench/rename", {"kind": "body", "id": body, "name": "Wing"})
    studio.api("/api/workbench/geometry/bind", {"body": body, "axis": "y", "parameter": "wing_length"})
    studio.api("/api/workbench/physics", {"analysis": "cfd"})
    studio.api("/api/workbench/features", {"type": "flow_volume"})
    studio.set_values(mesh_fineness_ratio=16, inlet_velocity=18)
    options = {**studio.api("/api/workbench")["settings"].get("solver_options", {}), "max_iterations": 60}
    studio.api("/api/workbench/settings", {"values": {"solver_options": options}})
    studio.api("/api/local/sync/reconcile", {})  # records config.h as in sync
    seed_rebuilds(studio)


def seed_rebuilds(studio):
    """A first rebuild takes about 4 s and a repeat about 0.2 s, so build the lengths the script uses ahead of time."""
    fabric = studio.api("/api/local/fabric")
    wing = next(p for p in fabric["parameters"] if p["name"] == "wing_length")
    start = wing["value"]
    for value in SCRIPT_LENGTHS + (start,):
        wing["value"] = value
        studio.api("/api/workbench/evaluate", fabric)  # evaluates only, nothing gets saved


def rehearse(workspace):
    """A full mesh and solve on a throwaway copy. Wakes WSL and tells you if the slot will hold."""
    copy = Path(tempfile.mkdtemp(prefix="pf-rehearsal-"))
    target = copy / "workspace"
    shutil.copytree(workspace, target, ignore=shutil.ignore_patterns(".git", ".paramfabric"))
    print("Rehearsing a mesh and CFD run on a throwaway copy...")
    studio = Studio(target)
    try:
        seed_case(studio, target)
        studio.set_values(wing_length=800)  # the wing that gets solved on camera
        started = time.time()
        job = studio.api("/api/workbench/solver/run", {"engine": "openfoam"})["job"]["id"]
        while True:
            state = studio.api(f"/api/workbench/solver/jobs/{job}")
            if state["status"] not in ("queued", "running"):
                break
            if time.time() - started > REHEARSAL_LIMIT_SECONDS:
                sys.exit(f"The rehearsal was still running after {REHEARSAL_LIMIT_SECONDS} s, so something is stuck. "
                         "If you changed the wing, thin faces can stall the mesher.")
            time.sleep(1)
        seconds = time.time() - started
    finally:
        studio.stop()
        shutil.rmtree(copy, ignore_errors=True)
    if state["status"] != "completed":
        sys.exit(f"The rehearsal failed: {state.get('error')}\nIs OpenFOAM installed? See the README.")
    summary = state["result"]["summary"]
    print(f"  Mesh and solve took {seconds:.0f} s (the script allows about {CFD_BUDGET_SECONDS} s).")
    print(f"  {summary['cells']:,} cells, drag {summary['drag']:.2f} N, peak speed {summary['max_velocity']:.0f} m/s")
    if not summary.get("reliable"):
        sys.exit("  The Studio doesn't rate this result as reliable, so don't record it. Check the wing and the settings.")
    if seconds > CFD_BUDGET_SECONDS:
        print("  Too slow to show in real time. Close other programs, or cut the wait in editing and show a sped-up label.")


def find_browser():
    candidates = [
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ]
    found = [path for path in candidates if os.path.exists(path)]
    return found[0] if found else shutil.which("google-chrome") or shutil.which("chromium")


def open_window(url, workspace, scale):
    browser = find_browser()
    if not browser:
        print(f"\nNo Chrome or Edge found. Open this yourself:\n  {url}")
        return None
    # A fresh profile means no remembered layout, no toolbars and no bookmarks on camera
    profile = workspace / ".paramfabric" / "demo-browser"
    return subprocess.Popen([
        browser, f"--app={url}", f"--user-data-dir={profile}", f"--force-device-scale-factor={scale}",
        "--window-position=0,0", f"--window-size={int(1920 / scale)},{int(1080 / scale)}",
        "--no-first-run", "--no-default-browser-check",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    parser = argparse.ArgumentParser(description="Prepare the 70 second demo recording.")
    parser.add_argument("--workspace", type=Path, default=Path.home() / "paramfabric-demo")
    parser.add_argument("--scale", type=float, default=1.25, help="interface zoom, 1.25 reads well in a 1080p video")
    parser.add_argument("--skip-rehearsal", action="store_true")
    parser.add_argument("--no-browser", action="store_true", help="set up and print the URL only")
    args = parser.parse_args()
    workspace = args.workspace.resolve()

    print(f"Resetting {workspace}")
    reset_workspace(workspace)
    create_pull_request(workspace)
    if not args.skip_rehearsal:
        rehearse(workspace)

    print("Importing the wing and setting up the case...")
    studio = Studio(workspace)
    try:
        seed_case(studio, workspace)
        if not args.no_browser:
            open_window(studio.url, workspace, args.scale)
        bin_dir = Path(sys.executable).parent
        print(f"""
Ready. Studio: {studio.url}

Before you press record:
  1. Open {workspace / 'params.yaml'} and {workspace / 'config.h'} in VS Code, next to the Studio window.
  2. Open a terminal in {workspace}
     and add Paramfabric to its PATH. In PowerShell: $env:Path = "{bin_dir};" + $env:Path
  3. Set OBS to 1920x1080. Turn off notifications.

For the 1:00 scene, in that terminal:
  git diff main {PR_BRANCH} -- params.yaml
  paramfabric ci-check --base main --head {PR_BRANCH} --approvals off --drift off

Ctrl+C here stops the Studio when you're done.""")
        studio.process.wait()
    except KeyboardInterrupt:
        pass
    finally:
        studio.stop()


if __name__ == "__main__":
    main()
