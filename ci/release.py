"""Launch a release candidate from a trusted Mac. Sign and publish separately."""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import platform
import shlex
import shutil
import subprocess as sp
import tempfile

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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hosted", action="store_true")
    parser.add_argument("--plan", action="store_true", help="show routing without dispatching")
    args = parser.parse_args()
    targets = routes(args.hosted)
    for name in ("mac", "linux", "windows", "arm64"):
        print(name, "local" if name in targets else "Blacksmith", flush=True)
    if args.plan:
        return
    sp.run(["git", "fetch", f"https://github.com/{REPO}.git", "refs/heads/main"], check=True)
    sha = output("git", "rev-parse", "FETCH_HEAD")
    if output("gh", "api", f"repos/{REPO}/commits/main", "--jq", ".sha") != sha:
        raise RuntimeError("Expected the current main commit before running local checks.")
    options = ["-f", "release_candidate=true"]
    with tempfile.TemporaryDirectory(prefix="crimson-candidate-", dir="/tmp") as folder:
        base = Path(folder)
        root = base / "src"
        root.mkdir()
        if targets:
            source = base / "source.tar"
            sp.run(["git", "archive", "-o", source, sha], check=True)
            sp.run(["tar", "xf", source, "-C", root], check=True)
        if "linux" in targets:
            key = gh("variable", "get", "CRIMSON_PUBLIC_KEY")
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
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            done = set(pool.map(lambda t: run_local(t, root), targets))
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
