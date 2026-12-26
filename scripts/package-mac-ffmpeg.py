"""Write the Mac source attachment from build-ffmpeg.sh's verified inputs."""
import gzip
import hashlib
import io
from pathlib import Path
import sys
import tarfile
import tempfile


ROOT = Path(__file__).resolve().parents[1]
NAME = "Crimson-macOS-FFmpeg-sources"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def tar_member(data, name):
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for member in archive:
            if member.name == name and member.isfile():
                return archive.extractfile(member).read()
    raise ValueError(f"Missing {name} in the pinned source")


def package(ff, ff_sum, x, x_sum, license_path):
    ffmpeg = ff.read_bytes()
    x264 = gzip.decompress(x.read_bytes())
    if sha(ffmpeg) != ff_sum or sha(x264) != x_sum:
        raise ValueError("The source archives changed after validation")
    license_text = tar_member(ffmpeg, ff.name.removesuffix(".tar.xz") + "/COPYING.GPLv2")
    if license_text != license_path.read_bytes():
        raise ValueError("The FFmpeg license does not match the tools in this build")

    # Repack the original Git tar stream so its gzip header contains no
    # machine name, filename or timestamp, even with a preexisting cache.
    normalized = io.BytesIO()
    with gzip.GzipFile(fileobj=normalized, mode="wb", filename="", mtime=0, compresslevel=9) as compressed:
        compressed.write(x264)
    files = {
        f"source/{ff.name}": ffmpeg,
        f"source/{x.name}": normalized.getvalue(),
        "COPYING.x264.txt": tar_member(x264, "x264/COPYING"),
        "bridges/ffmpeg/COPYING.txt": license_text,
        "README.md": (ROOT / "bridges/ffmpeg/README.md").read_bytes(),
        "LICENSE.txt": (ROOT / "LICENSE").read_bytes(),
        "THIRD-PARTY-NOTICES.txt": (ROOT / "THIRD-PARTY-NOTICES.txt").read_bytes(),
        "scripts/build-ffmpeg.sh": (ROOT / "scripts/build-ffmpeg.sh").read_bytes(),
        "scripts/package-mac-ffmpeg.py": Path(__file__).read_bytes(),
    }
    files["SHA256SUMS.txt"] = "".join(f"{sha(files[f])}  {f}\n" for f in sorted(files)).encode()
    dest = ROOT / "dist"
    dest.mkdir(exist_ok=True)
    # Do not pick up binaries or unrelated files from an old staging folder.
    with tempfile.TemporaryDirectory(dir=dest) as temp:
        bundle = Path(temp) / (NAME + ".tar.gz")
        with bundle.open("wb") as output, gzip.GzipFile(filename="", mode="wb", fileobj=output, mtime=0, compresslevel=9) as compressed:
            with tarfile.open(fileobj=compressed, mode="w", format=tarfile.USTAR_FORMAT) as archive:
                for name, data in sorted(files.items()):
                    meta = tarfile.TarInfo(f"{NAME}/{name}")
                    meta.mode = 0o755 if name == "scripts/build-ffmpeg.sh" else 0o644
                    meta.size = len(data)
                    archive.addfile(meta, io.BytesIO(data))
        sidecar = bundle.with_suffix(".gz.sha256")
        sidecar.write_text(f"{sha(bundle.read_bytes())}  {bundle.name}\n", encoding="ascii")
        bundle.replace(dest / bundle.name)
        sidecar.replace(dest / sidecar.name)
        print(f"Verified Mac sources and checksum in {dest / bundle.name} and {sidecar.name}")


if __name__ == "__main__":
    if len(sys.argv) != 6:
        sys.exit("Use scripts/build-ffmpeg.sh --release to stage matching tools and sources.")
    try:
        package(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), sys.argv[4], Path(sys.argv[5]))
    except (OSError, ValueError, tarfile.TarError) as error:
        sys.exit(f"Mac FFmpeg source packaging failed. {error}")
