#!/usr/bin/env python3
"""Check a local export against the edit and report pictures worth inspecting.

Uses FFmpeg and ffprobe. The cut points come from 'crimson show FILM --json'.
Visual measurements describe the images, never decide whether a look is good.
"""

import argparse
from fractions import Fraction
import json
from pathlib import Path
import statistics
import subprocess


def probe(path):
    result = subprocess.run([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-protocol_whitelist", "file",
        "-show_entries", "stream=width,height,time_base,duration_ts,avg_frame_rate:frame=best_effort_timestamp",
        "-of", "json", path,
    ], capture_output=True, check=True, text=True)
    if result.stderr.strip():
        raise ValueError(result.stderr.strip())
    data = json.loads(result.stdout)
    if not data.get("streams") or not data.get("frames"):
        raise ValueError("No decodable video frames")
    return data["streams"][0], [frame["best_effort_timestamp"] for frame in data["frames"]]


def check_timing(stream, pts, timeline):
    count, fps = timeline["total_frames"], timeline["fps"]
    if len(pts) != count or count <= 0:
        raise ValueError(f"Expected {count} frames, decoded {len(pts)}")
    spacing = 1 / (Fraction(stream["time_base"]) * Fraction(fps))
    previous = -1
    for i, observed in enumerate([*pts, stream["duration_ts"]]):
        if observed <= previous or abs(observed - spacing * i) > Fraction(1, 2):
            raise ValueError(f"Wrong presentation time at {i}, got {observed}, expected {float(spacing * i):.2f} ticks")
        previous = observed
    next_frame = 0
    for shot in timeline["shots"]:
        if shot["start_frame"] != next_frame or shot["end_frame"] <= next_frame:
            raise ValueError(f"Unexpected cut before {shot['id']}")
        next_frame = shot["end_frame"]
    if next_frame != count:
        raise ValueError(f"Edit ends at frame {next_frame}, movie ends at frame {count}")


def measurements(path, timeline):
    # Stream one small grayscale frame at a time. Compare across each cut
    # separately so an intentional change of camera cannot look like a flash.
    size = 160 * 90
    command = [
        "ffmpeg", "-v", "error", "-nostdin", "-xerror", "-protocol_whitelist", "file", "-i", path,
        "-map", "0:v:0", "-an", "-sn", "-vf", "scale=160:90:flags=area,format=gray",
        "-fps_mode", "passthrough", "-f", "rawvideo", "pipe:1",
    ]
    shots, previous = [], None
    with subprocess.Popen(command, stdout=subprocess.PIPE) as decoder:
        try:
            for cut in timeline["shots"]:
                start, end = cut["start_frame"], cut["end_frame"]
                changes, means, holds, flat = [], [], [], []
                join = None
                for i in range(start, end):
                    pixels = decoder.stdout.read(size)
                    if len(pixels) != size:
                        raise ValueError(f"Cannot read picture {i}")
                    means.append(sum(pixels) / size)
                    if max(pixels) - min(pixels) < 4:
                        flat.append(i)
                    if previous is not None:
                        delta = sum(abs(x - y) for x, y in zip(pixels, previous)) / size
                        if i == start:
                            join = round(delta, 3)
                        else:
                            changes.append(delta)
                            if pixels == previous:
                                holds.append(i)
                    previous = pixels
                shots.append({
                    "id": cut["id"], "start_frame": start, "end_frame": end,
                    "luma_range": [round(min(means), 2), round(max(means), 2)],
                    "median_change": round(statistics.median(changes), 3) if changes else None,
                    "largest_change_at": start + 1 + changes.index(max(changes)) if changes else None,
                    "largest_change": round(max(changes), 3) if changes else None,
                    "change_at_cut": join, "identical_thumbnails_at": holds, "uniform_thumbnails_at": flat,
                })
            if decoder.stdout.read(1):
                raise ValueError("Unexpected extra frames")
            if decoder.wait():
                raise ValueError("FFmpeg could not decode the complete movie")
        finally:
            if decoder.poll() is None:
                decoder.kill()
    return shots


def inspect(path, timeline=None):
    stream, pts = probe(path)
    if not timeline:
        timeline = {"total_frames": len(pts), "fps": str(Fraction(stream["avg_frame_rate"])),
                    "shots": [{"id": path.stem, "start_frame": 0, "end_frame": len(pts)}]}
    check_timing(stream, pts, timeline)
    return {"file": path.name, "width": stream["width"], "height": stream["height"],
            "frames": len(pts), "fps": timeline["fps"], "shots": measurements(path, timeline)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("movie", type=Path)
    parser.add_argument("--edit", type=Path, help="Path to the output of crimson show FILM --json")
    args = parser.parse_args()
    try:
        timeline = None
        if args.edit is not None:
            timeline = json.loads(args.edit.read_bytes())["timeline"]
        print(json.dumps(inspect(args.movie.resolve(), timeline), indent=2))
    except (OSError, ValueError, KeyError, ZeroDivisionError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
