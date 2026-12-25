"""Clips whose every picture says which clip and which frame it is, a sound that says which sample it is, and edits of them."""
import array, json, os, subprocess, wave
import numpy as np
os.makedirs("m", exist_ok=True)
def clip(name, no, n, w, h, fps, *args):
    p = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", *args, "m/" + name], stdin=subprocess.PIPE)
    b = w // 16; x = np.arange(w); y = np.arange(h)[:, None]
    for i in range(n):
        f = np.zeros((h, w, 3), np.uint8)
        f[..., 0] = (x * 255 // w); f[..., 1] = (y * 255 // h); f[..., 2] = 60 * no
        f[h // 2:h // 2 + 30, (i * 7) % (w - 30):(i * 7) % (w - 30) + 30] = 255
        for bit in range(16): # 12 for the frame, 4 for the clip
            f[0:b, bit * b:(bit + 1) * b] = 235 if ((no << 12 | i) >> (15 - bit)) & 1 else 20
        p.stdin.write(f.tobytes())
    p.stdin.close(); assert p.wait() == 0
clip("a.mp4", 1, 300, 1920, 1080, 30)
clip("b.mp4", 2, 300, 1920, 1080, 30, "-g", "250")
clip("c.mov", 3, 240, 1280, 720, 24)
# Same frame numbers, through a 10-bit decoder and the PQ-to-screen transfer.
subprocess.run(["ffmpeg", "-v", "error", "-i", "m/a.mp4", "-pix_fmt", "yuv420p10le", "-c:v", "libx265",
                "-preset", "ultrafast", "-x265-params", "log-level=error:pools=2:frame-threads=2",
                "-vf", "setparams=color_primaries=bt2020:color_trc=smpte2084:colorspace=bt2020nc",
                "-color_primaries", "bt2020", "-color_trc", "smpte2084", "-colorspace", "bt2020nc", "m/a-pq.mp4"], check=True)
tags = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                           "stream=color_primaries,color_space,color_transfer,pix_fmt", "-of", "json",
                                           "m/a-pq.mp4"]))["streams"][0]
assert tags == dict(color_primaries="bt2020", color_space="bt2020nc", color_transfer="smpte2084", pix_fmt="yuv420p10le"), tags
one = [n * 65000 // 48000 - 32500 for n in range(48000)] # left the place in the second, right the second
w = wave.open("m/ramp.wav", "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000)
for s in range(60):
    a = array.array("h", bytes(4 * 48000)); a[0::2] = array.array("h", one); a[1::2] = array.array("h", [s * 500 - 15000]) * 48000
    w.writeframes(a.tobytes())
w.close()
def edit(name, *clips):
    at, video = 0, []
    for file, length, start in clips:
        video.append(dict(path=os.path.abspath("m/" + file), at=at, len=length, in_ms=start, gain=0.0, len_ms=length * 1000 // 30, fps=30, fade_ms=0, motion=None, motion_offset_ms=0, motion_span_ms=0)); at += length
    sound = dict(path=os.path.abspath("m/ramp.wav"), at_ms=0, len_ms=at * 1000 // 30, in_ms=0, env=[dict(ms=0, gain=1.0)])
    json.dump(dict(w=1920, h=1080, fps=30, frames=at, video=video, audio=[sound], layers=[]), open(name, "w"))
edit("one.json", ("a.mp4", 240, 1000))
edit("hdr.json", ("a-pq.mp4", 240, 1000))
edit("cuts.json", ("a.mp4", 90, 1000), ("b.mp4", 75, 500), ("c.mov", 60, 2000), ("a.mp4", 45, 5000), ("b.mp4", 12, 0), ("a.mp4", 12, 8000), ("c.mov", 96, 0))
