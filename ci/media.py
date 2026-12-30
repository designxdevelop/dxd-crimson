"""Run Linux media suites in fresh, offline OrbStack containers on the release Mac."""
from pathlib import Path
import re
import shutil
import subprocess as sp
import tarfile
import tempfile
import time

import orbstack

FILES = {
    "player": (),
    "recorder-linux": ("display.mp4", "small.mp4", "window.mp4"),
    "recorder-wayland": ("wayland.mp4", "sway.log", "pipewire.log", "wireplumber.log",
                         "xdg-desktop-portal-wlr.log", "xdg-desktop-portal.log", "swaybg.log"),
}
PLATFORM = "linux/amd64"
STAGES = {"player": "ubuntu", "recorder-linux": "ubuntu", "recorder-wayland": "arch"}


def build_image(root, stage, work):
    # BuildKit sees only the toolchain recipe. No source, package or host mounts.
    image = work / (stage + ".iid")
    with (root / "ci/media.Dockerfile").open("rb") as recipe:
        try:
            sp.run([*orbstack.DOCKER, "buildx", "build", "--builder", "orbstack", "--platform", PLATFORM,
                    "--target", stage, "--load", "--iidfile", image, "--tag", "crimson-media:" + stage, "-"],
                   stdin=recipe, check=True, timeout=600)
        except (OSError, sp.SubprocessError) as exc:
            raise orbstack.Unavailable(f"Could not prepare {stage} media tools") from exc
    return image.read_text().strip()


def collect(archive, out, names):
    # Copy only the expected regular files. A successful service can have an empty log.
    with tarfile.open(archive, "r:") as src:
        if sorted(src.getnames()) != sorted(names):
            raise ValueError("Unexpected media outputs")
        for entry in src:
            if not entry.isfile() or entry.size > 64 * 1024 * 1024 or (entry.name.endswith(".mp4") and not entry.size):
                raise ValueError(f"Invalid recording or log: {entry.name}")
            with src.extractfile(entry) as stream, (out / entry.name).open("xb") as dst:
                shutil.copyfileobj(stream, dst)


def run(root, suite, package=None, image=None):
    """Check one suite against the untouched source export and return its evidence directory."""
    names = FILES[suite]
    if (suite == "recorder-linux") != (package is not None):
        raise ValueError("Only the X11 recorder requires the x64 package")
    source = root.parent / "source.tar"
    with tempfile.TemporaryDirectory(prefix=suite + "-", dir=root.parent) as folder:
        work = Path(folder)
        if image is None:
            image = build_image(root, STAGES[suite], work)
        if not re.fullmatch("sha256:[0-9a-f]{64}", image):
            raise ValueError("Expected a local image ID")
        if package is not None:
            source = shutil.copyfile(source, work / "input.tar")
            with tarfile.open(source, "a") as tar:
                tar.add(package, arcname=Path(orbstack.package("linux")).name)
        # Only Docker can return its startup code. Never propagate a suite's 75 or 125 as downtime.
        script = ('tar xf -; bash ci/media-check.sh "$1" >&2 || exit 1; shift; '
                  'if (( $# )); then tar -C out -cf - -- "$@"; fi')
        cid = work / "container"
        command = [*orbstack.DOCKER, "run", "--rm", "--pull=never", "--platform", PLATFORM, "--cpus=6",
                   "--pids-limit=1024", "--memory=7g",
                   "--network=none", "--user=1000:1000", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                   "--cidfile", cid, "-i", image, "bash", "-euc", script, "--", suite, *names]
        output = work / "output.tar"
        with source.open("rb") as src, output.open("wb") as dst:
            try:
                sp.run(command, stdin=src, stdout=dst, check=True, timeout=900 if suite == "player" else 600)
            except OSError as exc:
                raise orbstack.Unavailable("Could not start Docker") from exc
            except sp.CalledProcessError as exc:
                if exc.returncode == 125 and not cid.exists():
                    raise orbstack.Unavailable(f"Could not start {suite} container") from exc
                raise
            except (sp.TimeoutExpired, KeyboardInterrupt):
                orbstack.stop_container(cid)
                raise
        out = root.parent / "media" / suite
        out.mkdir(parents=True)
        if names:
            collect(output, out, names)
        return out


def check(root, sha, package):
    """Run after the CPU-intensive builds. Only completed checks enter the private handoff."""
    with tarfile.open(root.parent / "source.tar", "r:") as source:
        if not re.fullmatch("[0-9a-f]{40}", sha) or source.pax_headers.get("comment") != sha:
            raise ValueError("Media source does not match the release commit")
    path = root.parent / "media.tar"
    images = {}
    with tarfile.open(path, "w", format=tarfile.USTAR_FORMAT) as tar:
        for suite, names in FILES.items():
            started = time.monotonic()
            stage = STAGES[suite]
            package_input = package if suite == "recorder-linux" else None
            print(f"Checking {suite} in OrbStack", flush=True)
            try:
                if stage not in images:
                    images[stage] = None  # Don't retry a failed toolchain for the next suite.
                    images[stage] = build_image(root, stage, root.parent)
                if not images[stage]:
                    raise orbstack.Unavailable(f"No {stage} image")
                out = run(root, suite, package_input, images[stage])
            except orbstack.Unavailable as exc:
                print(f"{suite} unavailable ({exc}). Using Blacksmith.", flush=True)
                continue
            # A test failure or timeout propagates before we create any draft.
            (out / "commit").write_text(sha + "\n")
            if package_input is not None:
                (out / "package").write_text(orbstack.sha256(package) + "\n")
                names = (*names, "package")
            for name in (*names, "commit"):
                tar.add(out / name, arcname=f"{suite}/{name}")
            print(f"{suite} passed in {int(time.monotonic() - started)}s", flush=True)
    return path if tar.members else None
