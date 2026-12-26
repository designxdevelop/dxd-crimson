"""Offline Metal comparison for the candidate mode of build-bloodshot.sh."""
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import sys
import time

BRIDGE = Path(__file__).resolve().parents[1] / "bridges/bloodshot"
WIDTH, HEIGHT = 320, 180
FRAMES = [0, 12, 23]
STOCK = ["scene=product", "shape=perfume", "duration=1000ms", "orbit=-80",
         "light=1.15", "roughness=0.16", "samples=2"]
GLASS = STOCK + ["directed=true", "body=#ffebcd", "trim=#ecc286", "glow=#ffd49a",
                 "transmission=1", "level=0.55", "liquid=#de7924", "flutes=40",
                 "sweep=12", "lens=56", "distance=1.25", "dolly=0.04"]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(*command, stdin=None):
    try:
        return subprocess.run(command, input=stdin, capture_output=True, timeout=45, check=True).stdout
    except subprocess.CalledProcessError as exc:
        note = (exc.stderr or exc.stdout).decode(errors="replace").strip()
        raise ValueError(f"{command[0]} failed ({exc.returncode}). {note[-1200:]}") from None


def controls(binary):
    values = json.loads(run(binary, "--params", "--json"))["params"]
    return {v["name"]: v for v in values}


def compatibility(previous, candidate):
    for name, old in previous.items():
        new = candidate.get(name)
        if not new or old["type"] != new["type"] or set(old.get("choices", [])) - set(new.get("choices", [])):
            raise ValueError(f"Missing or incompatible studio control '{name}'. Check the candidate film API.")
        for key, sign in (("min", 1), ("max", -1)):
            if old.get(key) is not None and new.get(key) is not None and sign * (new[key] - old[key]) > 0:
                raise ValueError(f"Candidate narrows the {key} of '{name}'. Check existing shot compatibility.")
    for setting in GLASS:
        name = setting.split("=", 1)[0]
        if name not in candidate:
            raise ValueError(f"Missing directed studio control '{name}'. Check the prepared checkout.")
    return {"added": sorted(candidate.keys() - previous.keys()),
            "changed_defaults": sorted(k for k, old in previous.items() if old.get("default") != candidate[k].get("default"))}


def frame_rgb(ffmpeg, path):
    with path.open("rb") as stream:
        header = stream.read(24)
    if (header[:8] != b"\x89PNG\r\n\x1a\n" or int.from_bytes(header[16:20], "big") != WIDTH
            or int.from_bytes(header[20:24], "big") != HEIGHT):
        raise ValueError(f"Expected a {WIDTH}×{HEIGHT} PNG at {path}.")
    pixels = run(ffmpeg, "-v", "error", "-i", path, "-frames:v", "1", "-pix_fmt", "rgb24", "-f", "rawvideo", "-")
    if len(pixels) != WIDTH * HEIGHT * 3 or all(max(pixels[k::3]) - min(pixels[k::3]) < 20 for k in range(3)):
        raise ValueError(f"Incomplete or flat render at {path}. Inspect the candidate's Metal output.")
    return pixels


def render(binary, settings, folder, ffmpeg):
    args = ["--size", f"{WIDTH}x{HEIGHT}", "--fps", "24", "--no-audio", "--json"]
    for setting in settings:
        args.extend(["--set", setting])
    start = time.perf_counter()
    output = run(binary, *args, "--stills", folder, "--at", ",".join(f"f{i}" for i in FRAMES))
    wall_ms = round((time.perf_counter() - start) * 1000, 2)
    stats = json.loads(output)
    if [picture["frame"] for picture in stats["pictures"]] != FRAMES:
        raise ValueError("The candidate changed the selected frame indices. Inspect the Bloodshot stills contract.")
    frames = [frame_rgb(ffmpeg, folder / f"f{i}.png") for i in FRAMES]
    if len(set(frames)) == 1:
        raise ValueError(f"The turntable did not move. Inspect {folder}.")
    # Bloodshot measures evaluation, tracing and readback together. Keep the
    # cold first frame separate from subsequent reads in the same process.
    reads = [round(p["read_ns"] / 1e6, 3) for p in stats["pictures"]]
    warm = round(statistics.mean(reads[1:]), 3)
    print(f"  {folder.name:<20} {wall_ms:8.1f} ms wall, {warm:7.1f} ms mean warm frame", flush=True)
    return {"wall_ms": wall_ms, "read_ms": reads, "mean_warm_ms": warm,
            "rgb_sha256": list(map(digest, frames)), "stills": stats}, frames


def differences(a, b):
    delta = bytes(abs(x - y) for x, y in zip(a, b))
    return {"rgb_identical": a == b, "max_abs_8bit": max(delta),
            "mean_abs_8bit": round(sum(delta) / len(delta), 6)}, delta


def sheet(ffmpeg, path, rows):
    stride = WIDTH * 3
    pixels = b"".join(image[y:y+stride] for row in rows for y in range(0, stride * HEIGHT, stride) for image in row)
    run(ffmpeg, "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WIDTH * len(FRAMES)}x{HEIGHT * len(rows)}",
        "-i", "-", "-frames:v", "1", path, stdin=pixels)


def benchmark(out, baseline, compiler, revision, host, patched):
    candidate = out / "crimson_studio"
    installed = Path("/Applications/Crimson.app/Contents/Resources/bridges/ffmpeg/ffmpeg")
    options = [baseline.parents[1] / "ffmpeg/ffmpeg", BRIDGE.parent / "ffmpeg/ffmpeg", installed, shutil.which("ffmpeg")]
    ffmpeg = next((p for p in options if p and os.access(p, os.X_OK)), None)
    if ffmpeg is None:
        raise ValueError("Missing FFmpeg for pixel comparison. Build the bundled FFmpeg first.")
    previous = controls(baseline)
    change = compatibility(previous, controls(candidate))
    report = {"benchmark_version": 1, "approved_pin": json.loads((BRIDGE / "release.json").read_text()),
              "compiler": compiler, "checkout_revision": revision, "metal_header_sha256": host,
              "metal_patch": bool(patched), "machine": platform.machine(), "macos": platform.mac_ver()[0],
              "cpu": run("/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string").decode().strip(),
              "baseline": str(baseline), "baseline_sha256": digest(baseline.read_bytes()),
              "candidate_sha256": digest(candidate.read_bytes()), "film_sha256": digest((BRIDGE / "crimson_studio.blood").read_bytes()),
              "controls": change, "size": [WIDTH, HEIGHT], "fps": 24, "frames": FRAMES, "studies": {}}
    for name, settings in (("stock", STOCK), ("glass", GLASS)):
        entry = report["studies"][name] = {"settings": settings}
        rows = []
        if name == "stock" or all(setting.split("=", 1)[0] in previous for setting in settings):
            entry["baseline"], reference = render(baseline, settings, out / f"baseline-{name}", ffmpeg)
            rows.append(reference)
        else:
            print("  Baseline lacks directed glass controls. Recording candidate frames only.", flush=True)
        entry["candidate"], frames = render(candidate, settings, out / f"candidate-{name}", ffmpeg)
        rows.append(frames)
        if "baseline" in entry:
            metrics, deltas = zip(*(differences(a, b) for a, b in zip(reference, frames)))
            entry["comparison"] = metrics
            print(f"  {name} · {sum(m['rgb_identical'] for m in metrics)}/{len(metrics)} identical RGB frames", flush=True)
            amplified = bytes(min(255, i * 4) for i in range(256))
            rows.append([d.translate(amplified) for d in deltas])
        sheet(ffmpeg, out / f"{name}.png", rows)
    if digest(baseline.read_bytes()) != report["baseline_sha256"]:
        raise ValueError("The baseline changed during comparison. Run again against a stable build.")
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Inspect {out}/stock.png, glass.png and report.json. No renderer was installed.")


if __name__ == "__main__":
    try:
        benchmark(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), *sys.argv[3:])
    except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired) as exc:
        sys.exit(f"Bloodshot comparison failed. Check the candidate's --params and --stills --json support. {exc}")
