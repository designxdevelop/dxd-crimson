"""Build an unsigned Windows release in a freshly extracted, trusted release export."""
import argparse
import base64
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import zipfile

import windows_bundle as bundle
import windows_checks

ROOT = Path(__file__).resolve().parents[1]
RECIPES = ("scripts/build-port-ffmpeg.sh", "scripts/build-speech.py", "scripts/windows-build-deps.ps1")
MEDIA = ("bridges/ffmpeg/ffmpeg.exe", "bridges/ffmpeg/ffprobe.exe", "bridges/ffmpeg/COPYING.txt",
         "bridges/speech/whisper-cli.exe", "bridges/speech/whisper-LICENSE.txt", "bin/jfk.wav")
TREES = ("native/port/windows", "dist/film-sdk")


def cleanup_root(name):
    # Python must be able to remove Blood cache entries longer than MAX_PATH.
    if name.startswith("\\\\?\\"):
        return name
    if name.startswith("\\\\"):
        name = "UNC\\" + name[2:]
    return "\\\\?\\" + name


@contextmanager
def worker_home():
    # Give native tools ordinary paths. Only the directory manager uses extended paths.
    base = Path(tempfile.gettempdir()).absolute()
    root = cleanup_root(str(base)) if os.name == "nt" else str(base)
    with tempfile.TemporaryDirectory(prefix="cw-", dir=root) as folder:
        yield base / Path(folder).name


def transfer_program():
    # The compiler shell has its own PATH. Resolve the trusted executable before building.
    custom = os.environ.get("CRIMSON_TAILSCALE_BIN")
    default = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tailscale/tailscale.exe"
    exe = Path(custom) if custom else default
    if not exe.is_absolute() or not exe.is_file():
        raise FileNotFoundError("Set CRIMSON_TAILSCALE_BIN to the full path of tailscale.exe")
    return exe


def send_verified(program, archive, name, digest, inputs, target, env):
    # The launcher removes the source and build directories even when Taildrop fails.
    # A separate directory per delivery also avoids replacing a previous attempt.
    outbox = inputs.parent / "returns"
    outbox.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=outbox, prefix="crimson-"))
    package = folder / name
    try:
        shutil.copyfile(archive, package)
        if bundle.digest(package) != digest:
            raise ValueError("Windows transfer copy changed")
    except BaseException:
        package.unlink(missing_ok=True)
        folder.rmdir()
        raise
    try:
        subprocess.run([program, "file", "cp", package, target + ":"],
                       env=env, check=True, timeout=600)
    except (OSError, subprocess.SubprocessError, KeyboardInterrupt):
        print("The Windows build passed. Delivery unconfirmed. Check the Mac before resending.", flush=True)
        print("Retained", package, "SHA-256", digest, flush=True)
        raise
    print("Transferred", name, flush=True)
    package.unlink()
    folder.rmdir()


def dependencies(inputs):
    wanted = set(MEDIA + RECIPES)
    for folder in TREES:
        tree = inputs / folder
        if not tree.is_dir():
            raise ValueError("Missing dependency tree: " + folder)
        wanted.update(p.relative_to(inputs).as_posix() for p in tree.rglob("*") if p.is_file())
    for name in wanted:
        if not (inputs / name).resolve().is_relative_to(inputs.resolve()):
            raise ValueError("Input outside the dependency folder: " + name)
    return wanted


def record_inputs(build, directory):
    """Copy the media and native dependencies once, from a trusted cold build."""
    files = sorted(dependencies(build))
    directory.mkdir(parents=True, exist_ok=False)
    for name in files:
        target = directory / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(build / name, target)
    inventory = {name: bundle.digest(directory / name) for name in files}
    (directory / "inputs.json").write_text(json.dumps(inventory, indent=2) + "\n", encoding="utf-8")


def restore(inputs, root):
    # Only the dependencies are reusable. Both program binaries come from this source tree.
    files = json.loads((inputs / "inputs.json").read_text(encoding="utf-8-sig"))
    wanted = dependencies(inputs)
    if set(files) != wanted:
        raise ValueError("Windows dependency inventory changed. Refresh the build inputs.")
    for name in sorted(wanted):
        src = inputs / name
        if bundle.digest(src) != files[name]:
            raise ValueError("Windows input mismatch: " + name)
        if name in RECIPES and files[name] != bundle.digest(root / name):
            raise ValueError("Rebuild cached dependencies for " + name)
    for name in MEDIA:
        shutil.copyfile(inputs / name, root / name)
    for folder in TREES:
        shutil.copytree(inputs / folder, root / folder)


def build(inputs, key, destination):
    declaration = 'RELEASE_KEY: str = ""'
    update = ROOT / "src/update.blood"
    before = update.read_text(encoding="utf-8")
    if len(base64.b64decode(key, validate=True)) != 32 or before.count(declaration) != 1:
        raise ValueError("Expected one unset updater key and a valid public key")
    update.write_bytes(before.replace(declaration, 'RELEASE_KEY: str = ' + json.dumps(key)).encode())
    (ROOT / "bin").mkdir()
    (ROOT / "out").mkdir()
    restore(inputs, ROOT)
    downloads = inputs / "downloads"
    ps = ["pwsh.exe", "-NoProfile", "-NonInteractive", "-File"]
    run = windows_checks.run
    env = os.environ
    version = re.search(r'(?m)^    toolchain: "([\d.]+)"$', (ROOT / "package.blood").read_text())[1]
    if not subprocess.check_output(["blood", "--version"], text=True).startswith("blood " + version + " "):
        raise RuntimeError("Expected Blood " + version)
    env["BLOOD_CC"] = str(ROOT / "scripts/blood-cc.exe")
    run("clang.exe", "-fuse-ld=lld", "scripts/blood-cc.c", "-o", "scripts/blood-cc.exe", env=env)
    run("blood", "pkg", "fetch", "--offline", env=env)
    run("blood", "check", env=env)
    run("blood", "build", "--release", "dxd_crimson.main", "-o", "bin/crimson.exe", env=env)
    run(*ps, "scripts/build-windows-bloodshot.ps1", "-Downloads", downloads,
        "-Archive", downloads / "bloodshot.tar.gz", "-DxcArchive", downloads / "dxc.zip", env=env)
    windows_checks.check_source()
    vs = ["-StudioRoot", env["CRIMSON_VS_ROOT"]] if env.get("CRIMSON_VS_ROOT") else []
    run(*ps, "scripts/package-windows.ps1", "-Downloads", downloads, *vs, env=env)
    archive = ROOT / "dist" / bundle.ARCHIVE
    with zipfile.ZipFile(archive) as package:
        package.extractall(destination)
    windows_checks.check_gpu(destination / "Crimson/bin/crimson.exe")
    return archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--return-to", metavar="MAC", help="send the checked ZIP back to the release Mac via Taildrop")
    parser.add_argument("--record-inputs", type=Path, metavar="DIR",
                        help="copy dependencies from this trusted cold build to a new directory, then exit")
    args = parser.parse_args()
    if args.record_inputs is not None:
        if args.return_to:
            parser.error("--record-inputs never transfers a package")
        record_inputs(ROOT, args.record_inputs)
        return
    if os.name != "nt" or (ROOT / ".git").exists() or (ROOT / "bin").exists() or (ROOT / "dist").exists():
        parser.error("Use a fresh release export on Windows, outside any checkout.")
    if args.return_to and not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9.-]*", args.return_to):
        parser.error("Expected the release Mac's Taildrop name")
    data = json.loads((ROOT / "ci/windows-input.json").read_bytes())
    sha, key = data["sha"], data["public_key"]
    bundle.receipt(sha)  # validate before building
    if data.get("verification_only") and args.return_to:
        parser.error("A local rehearsal cannot be submitted for signing.")
    if args.return_to:
        program = transfer_program()
        # The temporary build home no longer exists when the ZIP is returned.
        transfer_env = dict(os.environ)
        for name in ("CRIMSON_RELEASE_KEY", "GH_TOKEN", "GITHUB_TOKEN"):
            transfer_env.pop(name, None)
    inputs = Path(os.environ["CRIMSON_WINDOWS_INPUTS"]).resolve()
    os.chdir(ROOT)
    # Keep settings, caches, the test workspace and the machine's installed app separate.
    with worker_home() as home:
        for name in ("APPDATA", "LOCALAPPDATA", "BLOOD_HOME", "BLOOD_CACHE_DIR", "XDG_CACHE_HOME",
                     "XDG_CONFIG_HOME", "CRIMSON_HOME", "TEMP", "TMP", "TMPDIR"):
            (home / name).mkdir()
            os.environ[name] = str(home / name)
        os.environ.update(HOME=str(home), USERPROFILE=str(home), CRIMSON_MCP_AUTO_SETUP="0",
                          GIT_CONFIG_GLOBAL=str(home / ".gitconfig"), CRIMSON_NO_UPDATE_CHECK="1")
        for name in ("CRIMSON_BIN", "CRIMSON_ROOT", "CRIMSON_BLOODSHOT_BIN", "CRIMSON_BLOODSHOT_SOURCE",
                     "FFMPEG_BIN", "BLOODSHOT_TRACE", "BLOODSHOT_WGPU_BACKEND", "CRIMSON_RELEASE_KEY",
                     "GH_TOKEN", "GITHUB_TOKEN", "PYTHONOPTIMIZE"):
            os.environ.pop(name, None)
        archive = build(inputs, key, home / "GPU test")
    if data.get("verification_only"):
        print("Local Windows rehearsal passed. No release receipt issued.")
        return
    bundle.mark(archive, sha)
    digest = bundle.verify(archive, sha, key, ROOT)
    name = "Crimson-Windows-" + sha[:12] + "-" + digest[:12] + ".zip"
    if args.return_to:
        send_verified(program, archive, name, digest, inputs, args.return_to, transfer_env)
    else:
        print(archive)
    print("Verified", sha, "SHA-256", digest, flush=True)


if __name__ == "__main__":
    main()
