# Verification & Exploratory Desktop QA

Crimson uses a layered verification loop designed to stay **fast** during iteration, **lean** on tokens/context, and **robust** against state-machine, media, FFI, and desktop UI regressions.

## 1. Automated Verification Layers

| Layer | Command | What it proves |
| --- | --- | --- |
| Fast inner loop | `blood check && blood test --skip-tag slow` (or `./scripts/build.sh --fast`) | Type/capability check + all fast Blood unit, model, property, and differential tests (~25s). Skips `@tag("slow")` multi-second tests. |
| Full Blood suite | `blood test --slowest 15` | All Blood tests (including `@tag("slow")`) with latency visibility so slow regressions surface immediately. |
| Exhaustive model checking (`pkg/verify`) | `blood test src/verify_models_tests.blood` | Exhaustive BFS `explore` + `conform` against real `merge.blood`, `edit.blood` (`History` undo/redo), and `job_ledger.blood` (`MemFs`), guarded by `verify.ReachTracker` (no vacuous passes) and `verify.breaks` mutation gates. |
| Property & differential tests (`pkg/verify`) | `blood test src/verify_props_tests.blood` | `verify.property` (ShortLex shrinking) and `verify.compare` differential checks covering `store.blood`, `migrate.blood`, `timing.blood`, `speed_ramp.blood`, `beat_cuts.blood`, `compositor_blood.blood`, and pure-Blood WAV helpers (`probe_wav_blood`, `wav_is_mono`). |
| Coverage-guided VM fuzzing | `blood test -k 'fuzz:' --fuzz 5s` | Runs Blood's built-in VM fuzzer directly on `(seed: u64, mut t: std.Tape)` targets across JSON serialization, timing, speed ramps, beat cuts, `.cube`/hex parsers, and compositor color/keying math. |
| Native FFI sanitizers | `blood test --ubsan`, `blood test --asan`, `blood test --guard` | Exercises Objective-C / C23 FFI (`native/crimson_*.m`, `native/port/*.c`) under UndefinedBehaviorSanitizer, AddressSanitizer, and guard allocator. |
| Exploratory end-to-end QA | `python3 tests/test_qa_exploratory.py --evidence-dir out/qa` | Black-box end-to-end run against the built `bin/crimson` binary from a clean workspace: CLI + MCP edits, offline audio/music, beat cuts + undo round-trip, direction/film controls, job ledger, headless UI panel renders across 3 window sizes, full MP4 export, `ffprobe` stream checks, and non-blank pixel checks. |

## 2. Running the Exploratory QA Harness

After building `bin/crimson` (`./scripts/build.sh` or `blood build --release dxd_crimson.main -o bin/crimson`):

```sh
python3 tests/test_qa_exploratory.py --evidence-dir out/qa
```

Artifacts saved under `out/qa/`:
- `panels/*.png`: headless renders of `editor`, `timing`, `look`, `frame`, `beats`, `music`, `music-loop`, `music-library`, `music-kits`, `music-midi`, `effect-library`, `mixer`, `export`, and `ideas` across `1440x900`, `720x760`, and `480x520`.
- `export_frames/*.png`: sampled frames from the exported MP4 (start, mid-timeline, end title card).
- `qa-reel-master.mp4`: assembled video with rendered picture + offline Blood Sound instruments and effects.
- `qa_report.json`: structured summary (version, timings, panel luminance stats, `ffprobe` video/audio stream metadata, and stage checks).

To test a packaged app bundle instead of `bin/crimson`:

```sh
CRIMSON_BIN=/path/to/Crimson.app/Contents/MacOS/Crimson python3 tests/test_qa_exploratory.py --evidence-dir out/qa
```

## 3. Independent, Implementation-Blind GUI QA Protocol

Automated tests verify invariants you already wrote down. To catch UX regressions, visual glitches, focus/shortcut bugs, and layout breakage that the implementer did not anticipate, run an **independent QA agent** in a fresh session:

1. **Keep the QA agent implementation-blind:**
   - Do **not** paste the code diff, implementation notes, or unit test assertions into the QA agent's prompt.
   - Give it only: (a) the user-facing goal / feature description, (b) the built binary or app bundle path, and (c) a clean `CRIMSON_HOME` workspace path.
2. **Drive the real desktop window with `cua-driver` (macOS / Linux / Windows):**
   - Launch the app with `CRIMSON_HOME=/tmp/qa-session CRIMSON_NO_UPDATE_CHECK=1 bin/crimson app`.
   - Snapshot the accessibility tree via `cua-driver` (`apps` / `computer` snapshot) and interact only through real window controls, menus, and keyboard shortcuts (`Space`, `S`, `Cmd/Ctrl+Z`, `Cmd/Ctrl+Shift+Z`, `Cmd/Ctrl+D`, `Escape`).
   - Resize the window across desktop and compact widths (`1440x900`, `720x760`, `480x520`) and visually inspect screenshots for clipping, overlapping controls, or blank canvases.
   - Verify end-to-end user journeys:
     - New project -> import/add clip -> trim/split/reorder -> undo & redo -> verify `project.json` matches what the UI shows.
     - Add offline instruments and effects from both engines, preview and apply Beat Cuts, then undo and check the original timeline.
     - With a controller connected, choose **Music → MIDI**, learn pads and capture a pass after the count-in. Check soft and hard strikes, sustain, **Undo pass**, device removal and reopening the saved clip without hardware.
     - Change octaves during the count-in and release a chord with the sustain pedal down. The click should continue. Disconnect a different MIDI device during the take, then change the audio output. Confirm the input keeps recording and the click resumes on time. If no output remains, restore it after the pass and choose **MIDI → Retry audio**.
     - Open Timing / Look / Frame / Mixer / Export sheets -> render/export -> confirm exported MP4 plays with both video and audio streams (`ffprobe`) and non-blank frames.
     - Quit cleanly and confirm no orphan `ffmpeg` / renderer helper processes remain.
3. **Cross-platform GUI parity harnesses:**
   - **macOS:** `python3 ci/editor.py bin/crimson out` + `python3 tests/test_qa_exploratory.py` + `cua-driver` live window session.
   - **Linux (X11 & Wayland):** `python3 tests/test_window.py Crimson/bin/crimson out` and `--wayland`, plus `python3 ci/editor.py` and `python3 tests/test_qa_exploratory.py`.
   - **Windows:** `./tests/test_window.ps1 Crimson\bin\crimson.exe out -WindowProgram Crimson\Crimson.exe` and `python -X utf8 tests/test_qa_exploratory.py`.
   - **Film GPU parity:** `python3 tests/test_film_gpu.py --hardware` on each physical desktop (see [platform-parity.md](platform-parity.md#local-film-rendering)).
4. **Report bugs as reproducible user symptoms:**
   - Record exact steps, screenshot evidence, `qa_report.json` / `ffprobe` output, and expected vs. actual behavior — then hand back to the implementer to add a regression test (`verify.property` / `Model` / E2E) before fixing.
