"""Launch a release candidate from a trusted Mac. Sign and publish separately."""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import subprocess as sp
import sys
import tempfile
import time
import zipfile

import windows_bundle

REPO = "designxdevelop/dxd-crimson"
SSH = ["ssh", "-oBatchMode=yes", "-oConnectTimeout=5", "-oServerAliveInterval=10",
       "-oServerAliveCountMax=3", "omarchy"]


def output(*cmd):
    return sp.check_output(cmd, text=True).strip()


def gh(*args):
    return output("gh", *args, "--repo", REPO)


def available(cmd):
    try:
        return sp.run(cmd, timeout=15, stdout=sp.DEVNULL, stderr=sp.DEVNULL).returncode == 0
    except (OSError, sp.TimeoutExpired):
        return False


def routes(hosted):
    if hosted:
        return []
    selected = []
    if (platform.system() == "Darwin" and platform.machine() == "arm64" and
            all(shutil.which(c) for c in ("blood", "cmake", "npm", "ffmpeg", "xcrun"))):
        selected.append("mac")
    if available(SSH + ["test \"$(uname -m)\" = x86_64 && podman info >/dev/null"]):
        selected.append("linux")
    return selected


def run_local(target, root):
    try:
        if target == "mac":
            sp.run(["ci/local-mac.sh"], cwd=root, check=True, timeout=1800)
        else:
            script = (root / "ci/local-linux.sh").read_text()
            bundle = root.parent / "linux.tar"
            with (root.parent / "linux-input.tar").open("rb") as src, bundle.open("wb") as dst:
                sp.run(SSH + ["bash -c " + shlex.quote(script)], stdin=src, stdout=dst,
                       check=True, timeout=3900)
        print(f"{target} validation passed", flush=True)
        return target
    except sp.CalledProcessError as exc:
        if exc.returncode == 75 or (target == "linux" and exc.returncode == 255):
            print("Worker or image unavailable. Using Blacksmith.")
            return None
        raise  # Never turn a test failure into a pass.
    except sp.TimeoutExpired:
        print(f"{target} timed out. Repeating the whole job on Blacksmith.")
        return None


def fetch_main():
    sp.run(["git", "fetch", f"https://github.com/{REPO}.git", "refs/heads/main"], check=True)
    sha = output("git", "rev-parse", "FETCH_HEAD")
    if output("gh", "api", f"repos/{REPO}/commits/main", "--jq", ".sha") != sha:
        raise RuntimeError("Expected the current main commit before running local checks.")
    return sha


def taildrop_name():
    """Treat a disconnected client or missing identity like an offline worker."""
    try:
        status = json.loads(sp.check_output(["tailscale", "status", "--json"], timeout=15))
    except ValueError as exc:
        raise OSError("Invalid Taildrop status") from exc
    identity = status.get("Self") if isinstance(status, dict) else None
    dns = identity.get("DNSName") if isinstance(identity, dict) else None
    local = dns.split(".", 1)[0] if isinstance(dns, str) else ""
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]*", local):
        raise OSError("Missing release Mac Taildrop name")
    return local


def prepare_windows(root, sha, key, destination):
    """Send reviewed main source + a public key. Nothing runs on receipt."""
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*", destination):
        raise ValueError("Expected a Taildrop device name.")
    if not key:
        raise RuntimeError("No updater verification key")
    local = taildrop_name()
    archive = root.parent / "source.zip"
    sp.run(["git", "archive", "--format=zip", "-o", archive, sha], check=True)
    with zipfile.ZipFile(archive, "a") as zipped:
        if zipped.comment != sha.encode() or "ci/local_windows.py" not in zipped.namelist():
            raise RuntimeError("The current main commit lacks the Windows worker.")
        zipped.writestr("ci/windows-input.json", json.dumps({"sha": sha, "public_key": key}))
    digest = windows_bundle.digest(archive)
    # A new attempt at the same commit may carry a different updater key.
    archive = archive.rename(root.parent / f"Crimson-Windows-source-{sha[:12]}-{digest[:12]}.zip")
    print(f"{archive.name} SHA-256 {digest}", flush=True)
    sp.run(["tailscale", "file", "cp", archive, destination + ":"], check=True, timeout=300)
    print("Run from PowerShell on the trusted Windows PC:", flush=True)
    print(r'pwsh -NoProfile -NonInteractive -File "$env:LOCALAPPDATA\CrimsonBuild\win-x64-v1\start-windows-worker.ps1" '
          rf'-Archive "$HOME\Downloads\{archive.name}" -Sha256 {digest} -ReturnTo {local}', flush=True)


def configured_pc():
    setting = sp.run(["git", "config", "--local", "--get", "crimson.windowsWorker"],
                     capture_output=True, text=True)
    return setting.stdout.strip() if setting.returncode == 0 else ""


def request_windows(root, sha, key, target):
    """An explicit operator launches the trusted PC job. Never execute incoming files automatically."""
    if not target:
        return False
    if not sys.stdin.isatty():
        print("No console for the Windows receipt. Use --prepare-windows and --windows-zip for batch builds.")
        return False
    try:
        prepare_windows(root, sha, key, target)
    except (OSError, sp.CalledProcessError, sp.TimeoutExpired) as exc:
        print(f"Windows worker unavailable ({type(exc).__name__}). Using Blacksmith.")
        return False
    print("Run the Windows worker now. Enter its SHA-256 here when it finishes, 'offline' for a missing worker"
          " or 'failed' for a failed build. Mac and Linux checks run in parallel.", flush=True)
    return True


def returned_windows(sha):
    # A downloaded file by itself never authorizes signing. Obtain its digest from the operator's
    # trusted session. The terminal buffers the response while local checks are still running.
    print("Waiting for the Windows receipt (SHA-256, offline or failed).", flush=True)
    response = sys.stdin.readline().strip().lower()
    if response == "offline":
        print("Windows unavailable. Using Blacksmith.")
        return None, None
    if not re.fullmatch(r"[0-9a-f]{64}", response):
        raise RuntimeError("Windows did not report success. Stopping before dispatch.")
    name = f"Crimson-Windows-{sha[:12]}-{response[:12]}.zip"
    package = Path.home() / "Downloads" / name
    # Taildrop may still be moving the completed file from its private staging area.
    for _ in range(20):
        if package.is_file():
            break
        time.sleep(0.5)
    return package, response


def stage_windows(package, expected, sha, key, root):
    """Only use a file explicitly paired with the trusted worker's digest."""
    if not package.is_file():
        print("Windows transfer not received. Using Blacksmith.")
        return []
    try:
        # Use a private copy so Downloads cannot change between verification and staging.
        archive = root.parent / windows_bundle.ARCHIVE
        shutil.copyfile(package, archive)
        digest = windows_bundle.verify(archive, sha, key, root, expected)
    except (OSError, ValueError, zipfile.BadZipFile, KeyError) as exc:
        print(f"Unusable Windows transfer ({exc}). Using Blacksmith.")
        return []
    tag = f"stage-windows-{sha}-{digest[:12]}"
    try:
        gh("release", "create", tag, str(archive), "--draft", "--target", sha,
           "--title", "Temporary Windows build for " + sha, "--notes", "CI transfer only. Do not publish.")
    except sp.CalledProcessError:
        print("Windows staging unavailable. Rebuilding on Blacksmith.")
        return []
    print("Windows package verified and staged for Actions signing.", flush=True)
    return ["-f", f"windows_bundle={digest}"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hosted", action="store_true")
    parser.add_argument("--plan", action="store_true", help="show routing without dispatching")
    parser.add_argument("--prepare-windows", metavar="PC", help="send trusted main source via Taildrop and exit")
    parser.add_argument("--windows-zip", type=Path, help="unsigned package returned by the Windows worker")
    parser.add_argument("--windows-sha256", help="digest reported separately by that worker")
    args = parser.parse_args()
    if args.prepare_windows is not None and not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*", args.prepare_windows):
        parser.error("expected a Taildrop device name")
    if (args.windows_zip is None) != (args.windows_sha256 is None):
        parser.error("pass --windows-zip and --windows-sha256 together")
    if args.windows_sha256 is not None and not re.fullmatch("[0-9a-f]{64}", args.windows_sha256):
        parser.error("expected a lowercase Windows SHA-256 digest")
    if sum([args.prepare_windows is not None, args.hosted, args.windows_zip is not None]) > 1:
        parser.error("choose one of --hosted, --prepare-windows or --windows-zip")
    if args.prepare_windows is not None:
        if args.plan:
            print(f"Prepare Windows on {args.prepare_windows} without dispatching Actions")
            return
        sha = fetch_main()
        with tempfile.TemporaryDirectory(prefix="crimson-send-") as folder:
            prepare_windows(Path(folder) / "src", sha, gh("variable", "get", "CRIMSON_PUBLIC_KEY"),
                            args.prepare_windows)
        return
    targets = routes(args.hosted)
    pc = "" if args.hosted or args.windows_zip or platform.system() != "Darwin" else configured_pc()
    for name in ("mac", "linux", "windows", "arm64"):
        route = "local" if name in targets else "Blacksmith"
        if name == "windows" and pc:
            route = f"local on {pc} with a trusted console, otherwise Blacksmith"
        if name == "windows" and args.windows_zip:
            route = "local archive, pending verification" if args.windows_zip.is_file() else "Blacksmith (ZIP missing)"
        print(name, route, flush=True)
    if args.plan:
        return
    sha = fetch_main()
    options = ["-f", "release_candidate=true"]
    with tempfile.TemporaryDirectory(prefix="crimson-candidate-", dir=None if os.name == "nt" else "/tmp") as folder:
        base = Path(folder)
        root = base / "src"
        root.mkdir()
        if targets or args.windows_zip or pc:
            source = base / "source.tar"
            sp.run(["git", "archive", "-o", source, sha], check=True)
            sp.run(["tar", "xf", source, "-C", root], check=True)
        if "linux" in targets or args.windows_zip or pc:
            key = gh("variable", "get", "CRIMSON_PUBLIC_KEY")
        if "linux" in targets:
            if not key:
                raise RuntimeError("No updater verification key")
            linux = base / "linux"
            shutil.copytree(root, linux, symlinks=True)
            update = linux / "src/update.blood"
            old = 'RELEASE_KEY: str = ""'
            text = update.read_text()
            if text.count(old) != 1:
                raise RuntimeError("Updater declaration changed")
            update.write_text(text.replace(old, 'RELEASE_KEY: str = ' + json.dumps(key)))
            sp.run(["tar", "--no-xattrs", "-cf", base / "linux-input.tar", "-C", linux, "."],
                   env=dict(os.environ, COPYFILE_DISABLE="1"), check=True)
        requested = pc and request_windows(root, sha, key, pc)
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            done = set(pool.map(lambda t: run_local(t, root), targets))
        if requested:
            args.windows_zip, args.windows_sha256 = returned_windows(sha)
        if args.windows_zip:
            options += stage_windows(args.windows_zip, args.windows_sha256, sha, key, root)
        if "mac" in done:
            options += ["-f", f"mac_checked={sha}"]
        if "linux" in done:
            bundle = base / "linux.tar"
            expected = {"dist/Crimson-Linux-x86_64.tar.gz", "dist/Crimson-FFmpeg-sources.tar.gz", "bin/jfk.wav"}
            if set(output("tar", "tf", bundle).splitlines()) != expected:
                raise RuntimeError("Unexpected Linux transfer contents")
            digest = hashlib.sha256(bundle.read_bytes()).hexdigest()
            tag = f"stage-{sha}-{digest[:12]}"
            try:
                gh("release", "create", tag, str(bundle), "--draft", "--target", sha,
                   "--title", "Temporary Linux build for " + sha, "--notes", "CI transfer only. Do not publish.")
            except sp.CalledProcessError:
                print("Staging unavailable. Rebuilding Linux on Blacksmith.")
            else:
                options += ["-f", f"linux_bundle={digest}"]
        if output("gh", "api", f"repos/{REPO}/commits/main", "--jq", ".sha") != sha:
            raise RuntimeError("Main changed during local validation. Restart for the new commit.")
        print(gh("workflow", "run", "build.yml", "--ref", "main", *options))


if __name__ == "__main__":
    main()
