"""Build Linux packages from a private export of main using OrbStack on the release Mac."""
import contextlib
import hashlib
from pathlib import Path
import re
import shutil
import subprocess as sp
import tarfile
import tempfile

DOCKER = ("docker", "--context", "orbstack")
# Controller target -> (Docker architecture, Crimson package architecture, ELF e_machine)
TARGETS = {"linux": ("amd64", "x86_64", 62), "arm64": ("arm64", "arm64", 183)}
TOOL_INPUTS = ("linux-build-deps.sh", "build-port-ffmpeg.sh", "build-speech.py")
SOURCES = "dist/Crimson-FFmpeg-sources.tar.gz"
FIXTURE = "bin/jfk.wav"


class Unavailable(RuntimeError):
    """No usable local builder. Actions can run the complete job instead."""


def available():
    # A selected Docker context might be a remote machine. Use only local OrbStack.
    def query(*args):
        return sp.check_output([*DOCKER, *args], stderr=sp.DEVNULL, timeout=12, text=True).strip()
    try:
        socket = query("context", "inspect", "orbstack", "--format", "{{.Endpoints.docker.Host}}")
        return socket.startswith("unix:///") and query("info", "--format", "{{.OperatingSystem}}") == "OrbStack"
    except (OSError, sp.SubprocessError):
        return False


def recipe(root, context):
    # Keep project files and the injected updater key out of Docker's image cache.
    # Changing just the Crimson version should not invalidate the toolchain.
    (context / "scripts").mkdir(parents=True)
    shutil.copyfile(root / "ci/linux.Dockerfile", context / "Dockerfile")
    for name in TOOL_INPUTS:
        shutil.copy(root / "scripts" / name, context / "scripts" / name)
    pin = re.findall(r'(?m)^    toolchain: "[0-9]+\.[0-9]+\.[0-9]+"$', (root / "package.blood").read_text())
    if len(pin) != 1:
        raise RuntimeError("Expected one pinned Blood compiler")
    (context / "package.blood").write_text(pin[0] + "\n")


def build(root, target):
    cpu, arch, _ = TARGETS[target]
    base = root.parent
    with tempfile.TemporaryDirectory(prefix="orb-" + arch + "-", dir=base) as folder:
        work = Path(folder)
        recipe(root, work / "context")
        platform = "linux/" + cpu
        image = work / "image"
        cid = work / "container"
        print(f"Preparing {platform} in OrbStack", flush=True)
        buildx = [*DOCKER, "buildx", "build", "--builder", "orbstack", "--platform", platform]
        try:
            sp.run([*buildx, "--target", "tools", "--output=type=cacheonly", work / "context"],
                   check=True, timeout=600)
        except (OSError, sp.CalledProcessError) as exc:
            raise Unavailable(f"Could not prepare the {platform} toolchain") from exc
        # This stage compiles FFmpeg and verifies the encoders. A failed check must stop the release.
        try:
            sp.run([*buildx, "--load", "--iidfile", image, "--tag", "crimson-release-linux:" + cpu,
                    work / "context"], check=True, timeout=2400)
        except OSError as exc:
            raise Unavailable("Could not start Docker") from exc
        except sp.CalledProcessError as exc:
            if not available():
                raise Unavailable("OrbStack disconnected during media preparation") from exc
            raise
        ref = image.read_text().strip()
        if not re.fullmatch("sha256:[0-9a-f]{64}", ref):
            raise RuntimeError("Expected a local image ID")
        # Stream the source into the Linux filesystem. No host volumes or credentials.
        # Do not let macOS share its case folding or extended attributes with the build.
        command = [*DOCKER, "run", "--rm", "--pull=never", "--platform", platform, "--cpus=5",
                   "--cidfile", cid, "-i", ref, "bash", "-euc",
                   'tar xf - && exec bash ci/local-linux.sh "$1"', "--", arch]
        with (base / "linux-input.tar").open("rb") as src, (base / (target + "-output.tar")).open("wb") as dst:
            try:
                sp.run(command, stdin=src, stdout=dst, check=True, timeout=3900)
            except OSError as exc:
                raise Unavailable("Could not start Docker") from exc
            except sp.CalledProcessError as exc:
                if exc.returncode in (75, 125):
                    raise Unavailable(f"OrbStack could not start the {platform} job or fetch packages") from exc
                raise  # Never turn a failing build or test into a fallback.
            except (sp.TimeoutExpired, KeyboardInterrupt):
                stop_container(cid)
                raise


def stop_container(cid):
    # Killing the Docker client alone can leave its container running.
    with contextlib.suppress(OSError, sp.TimeoutExpired):
        container = cid.read_text().strip()
        if re.fullmatch("[0-9a-f]{64}", container):
            sp.run([*DOCKER, "rm", "-f", container], timeout=30, check=False)


def package(target):
    return "dist/Crimson-Linux-" + TARGETS[target][1] + ".tar.gz"


def files(target):
    return [package(target)] + ([SOURCES, FIXTURE] if target == "linux" else [])


def verify(path, target, root, key):
    """Validate the package that the hosted compatibility checks will receive."""
    machine = TARGETS[target][2]
    version = re.search(r'(?m)^    version: "([\d.]+)"$', (root / "package.blood").read_text())[1]
    with tarfile.open(path, "r:gz") as archive:
        def data(name):
            entry = archive.getmember("Crimson/" + name)
            if not entry.isfile():
                raise ValueError(f"Missing packaged file {name}")
            return archive.extractfile(entry).read()

        if data("share/VERSION").decode().strip() != version:
            raise ValueError("Wrong Linux version")
        for name in ("bin/crimson", "share/bridges/bloodshot/crimson_studio", "share/bridges/ffmpeg/ffmpeg",
                     "share/bridges/ffmpeg/ffprobe", "share/bridges/speech/whisper-cli"):
            raw = data(name)
            if not raw.startswith(b"\x7fELF\x02\x01") or int.from_bytes(raw[18:20], "little") != machine:
                raise ValueError(f"Wrong architecture in {name}")
            if name == "bin/crimson" and (not key or key.encode() not in raw):
                raise ValueError("Linux updater verification key missing")


def collect(root, targets, key, out):
    """Check members before writing the single draft upload. Each architecture is optional."""
    out.mkdir()
    names = []
    for target in sorted(set(targets).intersection(TARGETS)):
        wanted = files(target)
        with tarfile.open(root.parent / (target + "-output.tar"), "r:") as src:
            if sorted(src.getnames()) != sorted(wanted):
                raise ValueError(f"Unexpected {target} transfer contents")
            for name in wanted:
                entry = src.getmember(name)
                if not entry.isfile() or not entry.size:
                    raise ValueError(f"Missing {name}")
                with src.extractfile(entry) as stream, (out / Path(name).name).open("xb") as dst:
                    shutil.copyfileobj(stream, dst)
                names.append(name)
        verify(out / Path(package(target)).name, target, root, key)
    if not names:
        raise ValueError("No Linux packages")
    return names


def prepare(root, targets, key, destination):
    """Expose a rehearsal only after both packages have been completely written and checked."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".crimson-linux-", dir=destination.parent) as folder:
        checked = Path(folder) / "checked"
        collect(root, targets, key, checked)
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(destination)
        checked.rename(destination)


def bundle(root, targets, key, *, check_media=None):
    out = root.parent / "checked"
    names = collect(root, targets, key, out)
    evidence = None
    if check_media and package("linux") in names:
        evidence = check_media(out / Path(package("linux")).name)
    path = root.parent / "linux.tar"
    with tarfile.open(path, "w", format=tarfile.USTAR_FORMAT) as tar:
        for name in names:
            tar.add(out / Path(name).name, arcname=name)
        if evidence:
            tar.add(evidence, arcname="media.tar")
    return path, sha256(path)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as src:
        for block in iter(lambda: src.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()
