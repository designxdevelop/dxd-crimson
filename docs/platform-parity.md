# Crimson on Mac, Windows and Linux

The [releases](https://github.com/designxdevelop/dxd-crimson/releases/latest) have the finished versions. This page has the test builds, the requirements and what was checked on each system. The [Crimson workflow](https://github.com/designxdevelop/dxd-crimson/actions/workflows/build.yml) keeps each full run's builds, the matching FFmpeg sources, window captures and sample exports together. Pick the same successful run for every file. Unzip the GitHub artifact once to get the installer or the tarball.

| System | What to try |
| --- | --- |
| Mac | The [published Mac app](https://github.com/designxdevelop/dxd-crimson/releases/latest) is the last stable version. To build it yourself, use [the Mac build steps](../README.md#build-it-yourself) on Apple silicon with macOS 15 or later. |
| Windows x64 | Use `Crimson-Windows-Installer` for the per-user installer or extract `Crimson-Windows-x86_64` in a test folder. The installer sets up Start and the command line. The test executables are unsigned. |
| Linux x86-64 | Extract `Crimson-Linux-x86_64.tar.gz` to a new folder and run `Crimson/bin/crimson app`. For an installed copy use the command below. |
| Linux ARM64 | Use `Crimson-Linux-arm64.tar.gz` and the same commands. See the 3D exception below. |

To install a Linux test archive for the current user, run this in the matching source checkout with the tarball in the current directory. The installer updates an existing user installation. Use the extracted program directly to leave that installation alone.

```sh
CRIMSON_ARCHIVE="$PWD/Crimson-Linux-x86_64.tar.gz" sh scripts/install.sh
```

Set `CRIMSON_HOME` to a fresh directory to try a project separately. Use **New Project**, import a clip and try the timeline while the setup bar runs. `crimson setup` resumes setup and `crimson doctor` shows what Crimson found. The [build notes](native-port.md) list CPU and graphics requirements. In particular, x64 needs x86-64-v3 with AVX2. Linux needs glibc 2.34 or newer, an appropriate Vulkan driver for the window and ARM dot product support on ARM64.

## What has been exercised

Each cell names the strongest check completed for that feature. **App** means a running window, **layout** an offscreen render, **media** an actual file or frame and **package** a test with the installed program. **Test** means the relevant editor or model logic ran. **Double** means an external service, agent or device was simulated. **Open** marks a check still outstanding. A successful local double says nothing about account access, billing or availability at the service.

| Feature | Mac | Windows | Linux |
| --- | --- | --- | --- |
| New, open, recent, save, duplicate and portable projects | App | App | Test |
| Import media, select clips, undo and redo | Test | App | App |
| Left rail, clocks and preview bounds at 1440 × 900, 720 × 760 and 480 × 520 | Layout | App | App |
| Clip context menu and keyboard shortcuts | Test | App | App, X11 and Wayland |
| Multi-select, move, marquee, copy, paste and duplicate | Test | Test | Test and App |
| Trim, slip, split, snapping, undo, fades and close gap | Test | Test | Test and App |
| Fold layers, raise and lower a clip, trim and mute overlays | Media | Media | Media |
| Playback, variable frame times, reverse, hold, speed and seek | Media | Media | Media |
| Pause and split at the displayed frame, resize and SIGTERM save | Test | Test | App, X11 and Wayland |
| Ideas, storyboard, cast, references, style and Director | Double | Test | Double |
| Chat with the selected clip and reject changes to other clips | Double | Test | Double |
| Claude Code button and selected clip context | Test | App with double | App with double |
| Images, AI video, music and budget checks | Double | Test | Double |
| Voiceover streaming, partial responses and service errors | Double | Double | Double |
| One to four takes, keep old files, switch takes and retry | Double | Test | Double |
| Sound effects through Codex | Double | Test | Double |
| Bloodsynth effects, notes, chords, drum patterns and editable loops | Media, layout | Media, layout | Media, layout on ARM64 and x86-64 |
| Blood Sound instruments, kits and effects | Open | Media, layout | Media, layout on x86-64 under WSL |
| MIDI controller input, pad learning and recording | CoreMIDI, open | WinMM, double | ALSA sequencer, double on x86-64 under WSL |
| Motion rows, graph, easing, keyframes, grouping and transforms | Test | Test | Test |
| Editor and compositor numeric agreement | 42,242 checks | 42,242 checks | 42,242 checks |
| Text by character, word and line, parents, four matte modes and shutter blur | Media | Media | Media |
| Website motion, title cards, camera crop and reframing | Media | Media | Media |
| Baku worlds, 3D film titles and Blender scenes | Media | Media | Media on x64 |
| Title sequences, credits and world recovery after interruption | Double | Test | Double |
| Screen and window recording, countdown, stop and discard | Double | Media | Media on X11, a display on Wayland |
| Microphone and computer sound from physical devices | Open | Open | Open |
| Words, timed transcript, delete a quote, shorten pauses and caption | Media | Media | Media |
| SRT, timed captions and transcription request checks | Test | Test | Test |
| Voiceover, effects, music ducking and overlapping film sound | Media | Media | Media |
| 4K, SDR, PQ, HLG, H.264, HEVC, ProRes and alpha export | Media | Media | Media |
| Batch export, copy to folder, contact sheets and timeline files | Media | Test | Media |
| Resolve import, sync and delivery | Double | Test | Double |
| Preview, range requests and media validation | Media | Media | Media |
| Command line and MCP tools | Media | Test | Package |
| Model selection, saved settings and provider errors | Double | Test | Double |
| Setup, progress, checksum rejection and resumed downloads | Test | Test | Package |
| Updating the running command and MCP server, rejecting invalid updates | Test | Package | Package |
| Installer and removal | Open | Package | Package |

The checks live in [the build workflow](../.github/workflows/build.yml), [the Mac suite](../ci/mac.py), [the player harness](../ci/player/run.sh) and [tests](../tests). `blood test` covers shared editor state and platform-specific branches. Frame tests decode the exported files. Service tests use local stand-ins and synthetic credentials. No live generation is required.

## Offline sound effects

**Effect** and **Music** share Blood Sound and Bloodsynth presets, scores, editor controls, CLI and MCP tools across desktops. Local previews use AVFoundation on Mac and the existing miniaudio player on Windows and Linux. Project audio is 24-bit stereo WAV at 48 kHz.

The Blood Sound integration was exercised on Windows x64 with an Intel Core i7-14700F. The editor, CLI, MCP and export tests cover all three sound libraries (pitched instruments, drums and effects). The render sweep covered each voice at the fastest step length with light and hard strikes, every drum hit and both pitch extremes for each effect. Mac and native Linux still need these runs with the new engine.

### MIDI controllers

Use **Music → MIDI** or `crimson audio midi --json` to inspect the inputs. Windows uses WinMM, macOS uses CoreMIDI and Linux reads the ALSA sequencer (`/dev/snd/seq`). The Linux user needs permission to access the sequencer. All three use the same note, velocity, pad mapping, click and pass recording code. Only MIDI input is supported. The saved score and rendered WAV travel with a project. Learned pads stay in the local workspace.

Windows x64 and Ubuntu x86-64 under WSL passed the full Blood suite, native mixer tests, CLI and MCP previews, editor layouts and a video export with Blood Sound audio. The Windows run used an Intel Core i7-14700F. Simulated WinMM inputs exercised keys and pads, sustain, controller resets, port reordering, audio failure and retry, recording, undo and CLI/MCP capture. The Linux reader processed simulated ALSA records while the UI was stalled. Address and undefined behavior sanitizers covered the Linux queue and mixer.

No physical MIDI controller was connected. WSL did not expose a sequencer device. Mac compilation, Linux ARM64, a live ALSA subscription, physical USB hot-plugging, audio route changes and input-to-speaker latency still need verification.

On each desktop, connect a controller, refresh the list, learn two pads, record a pass and add a second layer. Check the click against the first downbeat, soft and loud strikes, octave switching, held notes, sustain, undo and disconnect. Switch the audio output during a pass. If monitoring stops, restore the output and use **MIDI → Retry audio** after the pass. Reopen the project without the controller, regenerate a missing WAV and compare the exported beat. See [MIDI keyboards and drum pads](editing.md#midi-keyboards-and-drum-pads).

### Earlier Bloodsynth checks

The CLI, MCP, shot anchors, portable projects and preview mixer were exercised on an Apple M2 Max and in AlmaLinux 9 containers on that Mac, both ARM64 and emulated x86-64. The export check used a four-impact timeline. The Linux runs regenerated missing WAVs from a Mac project before export. The first emulated x86-64 video encode stalled. Two subsequent exports completed, and the hit times agreed with Mac and ARM64 to within one sample.

On 2.2.1, the 16 original presets were tested on Windows x64 and Linux x86-64 hardware. Both systems reproduced all 64 takes in the Switchback project. Earlier checks under Wine 11.0 on the Mac covered the Windows preview mixer and editing a Mac project.

The expanded 48-preset library produced identical 24-bit WAVs at six settings per preset on the M2 Max, in both AlmaLinux containers and in a standalone Windows x64 build of the sound renderer under Wine 11.0. The Mac and Linux builds passed CLI, MCP, layout and offline mixer checks. The signed Mac 2.2.1 app opened and exported the 32 new WAVs in a portable project. Editing or regenerating the new sounds needs the expanded build. The expanded Windows editor and physical speaker playback remain untested.

For 2.3, 80 additional renders covering all 12 instruments, drum hits, chords and loops matched byte for byte on the same four targets. The Mac and both Linux builds passed the music CLI, MCP and editor tests, including note and drum selection, clip updates and regeneration of a missing WAV. The Windows comparison used the standalone x64 synthesis code under Wine.

After building Crimson, run `python3 tests/test_bloodsynth.py` and `python3 tests/test_bloodsynth_music.py` for the CLI and MCP checks and `python3 tests/test_audition.py` for the speaker-free mixer test.

## Beat cuts (shipped in 2.5.x)

All three desktops share the same editor controls, CLI and MCP implementation. Imported audio uses the bundled FFmpeg decoder. Local instrument and drum parts use the saved score. The preview lives in the editor window. Applied cuts use regular shots and the existing take ID, so older projects need no conversion.

Run `python3 tests/test_beats.py --render` after building. It checks CLI, MCP, the editor's background job, portable undo and the picture and sound of 60 fps camera footage on a 24 fps timeline. Run `python3 ci/editor.py bin/crimson out` for the desktop layouts and `blood test` for the controls and edit history.

The CLI, MCP and export checks passed on an Apple M2 Max and in local AlmaLinux 9 containers on that Mac, using native ARM64 and emulated x86-64. The inspector rendered at 1440 × 900, 720 × 760 and 480 × 520 on Mac, Ubuntu ARM64 and AlmaLinux x86-64. Both Linux layout checks used Mesa software Vulkan.

An edit made on Mac could be undone after moving the project to either Linux build. Linux edits also reopened and could be undone on Mac. Crimson 2.3.0 read the resulting projects before and after undo.

On a disposable copy of a 96-second project, 25 cuts preserved all 5,760 frames of the 640 × 360 lossless export and every decoded stereo sample at 48 kHz. A second timeline kept all 347 music clips and 36 effects in place, including 28 effects intentionally placed between sixteenth notes.

The shared Blood code compiled to Windows x64 object files. Linking the Windows desktop application and running the editor, decoder and export on Windows hardware remain untested.

## Creative editing and finishing in 2.4 and 2.5

All 2.4 and 2.5 features are shipped in Crimson 2.5.x. They share the same project model, undo history (`save_edit_group`), inspector tabs (**Clip | Timing | Look | Frame**), timeline **Mixer** sheet, focused **Templates** sheet (with **More in Workshop**), CLI and MCP implementations across macOS, Linux and Windows.

| Capability | macOS | Linux / Windows C port |
| --- | --- | --- |
| Beat detection, probing & loudness normalization | Pure-Blood RIFF/WAVE `probe_wav_blood` in `probe_media`, `audio.decode_wav` + `PolyphaseResampler` beats, `bass_of_wav_blood` / `fit_music_wav_blood`, and `measure_lufs`/`encode_wav_i16` loudness boost for WAV stems (<= 128 MB); FFmpeg fallback for compressed audio | Same pure-Blood WAV path and FFmpeg fallback |
| Speed ramps, transitions, easing | Blood `motion` package via unconditional `@export("crimson_blood_ease")`, `crimson_blood_keyframe_ease` and `crimson_blood_speed_source_ms` called by `native/crimson_motion.m` & `native/crimson_render.m`, plus `crimson_blood_parse_hex` | Same Blood `@export` functions plus multi-threaded `crimson_blood_transition_rows` (`dip`, `wipe`, `slide`, `zoom`, `custom`) via `parallel()` in `native/port/media.c` & `native/port/motion.c` |
| Color grading, `.cube` 3D LUTs, shot matching, masks, `behindSubject` | Blood `color` package (`parse_hex`, SWAR `.cube` loader `crimson_blood_cube_size`/`crimson_blood_cube_load`, linear `from_srgb_u8`/`relative_luminance` shot matching) + Blood `image` still decode/resize + Core Image kernels (`CIColorCubeWithColorSpace`) | Blood `color` package loader + hoisted scalar Rec.2020 <-> sRGB multi-threaded `crimson_blood_grade_rgba` (tetrahedral 3D LUT), `crimson_blood_luma_key`, `crimson_blood_chroma_key` (with despill) and `crimson_blood_parse_hex` via `parallel()` in `native/port/motion.c` |
| Smart reframing (`reframe`) | Pure-Blood `image.decode`/`resize` for still images; FFmpeg frame decode for video clips | Same pure-Blood still path and FFmpeg video decode |
| Background removal (`remove-bg`) | Vision matte bridge (`bridges/matte/matte`) with pure-Blood multi-cue segmentation fallback (`engine: "blood"`, still PNGs via `image.png_encode`) | Pure-Blood multi-cue segmentation (`engine: "blood"`, zero FFmpeg for still PNGs; FFmpeg raw decode/H.264 mux for video) |
| Multi-bus mixer, EQ, comp, reverb, sidechain, LUFS & stems | Pure-Blood `audio` package DSP (`CytomicSvf`, `GlueCompressor`, `HouseholderFdnReverb`, `equal_power_pan`, `measure_lufs`, `master_buffer_lufs`, `decode_wav`/`encode_wav_i24`) shared across export, stems and live preview | Same pure-Blood `audio` DSP engine shared across export, stems and live preview (FFmpeg used only to decode compressed audio containers and encode FLAC) |

All 10 `@export("crimson_blood_*")` primitives are linked unconditionally across macOS, Linux and Windows (`CRIMSON_BLOOD_LINKED` and legacy C/Obj-C `#else` fallbacks were removed). Standalone C harnesses (`tests/test_motion.sh`, `tests/test_decoding.sh`, `ci/player/run.sh`) link `blood build --emit cdylib` when `blood` is installed, with `tests/blood_harness_stub.c` used only in bloodless offline player containers where `motion=None`.

**Verified locally (Crimson `2.5.x`, shipped):**
- **Apple M2 Max (macOS):** `./scripts/build.sh` (`ok: check`, 650/650 Blood tests, 0 non-advice lint warnings/errors, `crimson 2.5.0`), `bash tests/test_motion.sh` (linking real `libcrimson_blood.dylib`, `Crimson compositor tests passed`), `bash tests/test_decoding.sh` (real `cdylib` and stub fallback), all 9 Python E2E suites (`test_color.py` with exact SDR `[454, 708, 872, 940]`, PQ `[771, 876, 923, 940]` and HLG `[692, 847, 916, 940]` fades and pure-Blood mono WAV loudness boost, `test_beats.py --render`, `test_motion_pixels.py`, `test_bloodsynth_music.py`, `test_over.py`, `test_studio.py`, `test_15_workflow.py`, `test_24_creative.py --render` and `test_25_finishing.py --render`), and all 30 `ci/editor.py` UI layout renders (`1440×900`, `720×760`, `480×520`).
- **Linux ARM64 (`crimson-release-linux:arm64` via OrbStack):** `blood check`, `blood build --release` (0 clang warnings), **650/650** Blood tests, `test_beats.py --render`, `test_24_creative.py --render`, and `test_25_finishing.py --render`.
- **Linux AMD64 (`crimson-release-linux:amd64` via OrbStack):** `blood check`, `blood build --release` (0 clang warnings), **650/650** Blood tests (including 64-pixel Rec.2020 blue grade and chroma blue regression checks), `bash tests/test_decoding.sh` (real `cdylib` and stub fallback), `test_beats.py --render`, `test_24_creative.py --render`, `test_25_finishing.py --render`, and `test_color.py` (SDR `[454, 708, 871, 940]`, PQ `[771, 876, 923, 940]`, HLG `[692, 848, 917, 940]`).
- **Windows x64 LLVM IR:** `blood build --release --emit ir --target x86_64-pc-windows-msvc` emitted all 274 shards cleanly.
- **Remaining gaps:** Linking and running the Windows x64 desktop application (editor, FFmpeg fallback, Vision fallback and exports on real Windows hardware) and physical Linux GPU / desktop runs remain untested.

## Local Film rendering

Open a project, choose **Try the 3-shot Bloodshot demo**, then **Preview shot**. The same [Film sequence](character-film.md) works in the editor, the CLI and MCP. Local Film rendering requires Crimson 2.1.0 or later on Windows and Linux. Mac users can also render Film in 2.0.0. You can open a project and play its finished clips on a machine without the renderer.

| Desktop | Local rendering |
| --- | --- |
| Mac with Apple silicon | Metal |
| Windows x64 | wgpu with Vulkan or Direct3D 12 |
| Linux x86-64 and ARM64 | wgpu with Vulkan |

Run `crimson doctor --json` and check `tools.bloodshot` to confirm the program can load its controls. That check works without a display. On Linux, the installer reports missing runtime libraries. On Debian or Ubuntu, the additional packages are `libglu1-mesa libfribidi0 libexif12 libcairo2`.

To run Film over MCP without fetching unrelated tools at startup, set `CRIMSON_MCP_AUTO_SETUP=0` in the MCP server environment. Tools you explicitly request can still download their dependencies.

On Windows and Linux, the renderer asks the GPU for the buffer size needed for larger canvases. A 4096×2160 frame needs 135 MiB per shutter buffer. On adapters limited to 128 MiB, choose 3840×2160. Run `python3 tests/test_film_gpu.py --dci` to render and decode a full DCI 4K frame on a capable GPU.

On Windows and Linux the renderer can use the CPU for unsupported operations. A software Vulkan adapter can also render a complete movie. To check a physical GPU, set `CRIMSON_BIN` to the absolute path of the packaged CLI and run these from the source directory with Python 3.

```sh
python3 tests/test_film_gpu.py --hardware
python3 tests/test_character_film.py --render
python3 tests/test_bloodshot.py
python3 tests/test_directed_bloodshot.py --sections
```

The first check renders three shots with two water surfaces, a fountain, snow, sparks and fire. It decodes every frame, checks motion and contrast, and verifies the final 24-frame export. On Windows and Linux it requires a hardware adapter and GPU tracing for each shot. It also renders three fixed-camera stills, advancing each water surface separately to catch frozen or coupled ripples. Use `--pools` to run only those stills. Use `--wgpu` to test the movie pipeline on software Vulkan. The other tests cover a longer sequence, product scenes, lettering, display shots, camera framing and the timing of joined sections. [Custom Film code](film-code.md) has its own compiler setup and explicit trust step.

### Hardware tested for 2.1.0

The three-shot reel, independent water surfaces and a 4096×2160 frame passed on an M2 Max with Metal, a GeForce RTX 5070 Ti with both Vulkan and Direct3D 12, and Intel UHD Graphics (Ice Lake GT1) with Vulkan on Linux. On the Intel GPU, the automatic and explicitly selected wgpu renders matched byte for byte.

Linux ARM64 was tested with software Vulkan. Debian 13 rendered the 24-frame reel. Debian 12 passed both water checks and a four-frame product shot, but its full character sequence timed out. Both software adapters reported a 128 MiB buffer limit. A physical ARM64 Linux GPU still needs testing.

## Where systems differ

- **Linux coverage.** The x86-64 package is tested on Arch, Debian 12 and 13, Fedora, openSUSE Tumbleweed and Ubuntu 22.04 and 24.04. The desktop checks use X11 and Sway. The architecture and driver requirements above still apply. A terminal and MCP work without the Vulkan window.
- **Intel laptop.** The x86-64 package sustained 29.95 fps for 1080p30 HEVC Main 10 PQ with VA-API on Iris Plus under Omarchy and Hyprland. All 122 consecutive frames appeared. The software fallback sustained 29.9 fps. The same footage in reverse at 2x shows 43 to 45 pictures a second, with one gap of up to half a second near the start. A jump to a distant place takes 0.26 to 0.49 seconds. Rotated phone clips do not use this faster decoding. The native 557 × 722 window showed the clocks and all 14 tools, including Words and Style. Measuring display calibration or physical audio needs separate testing.
- **Linux ARM64.** The pinned Baku release has no native Linux ARM64 download. Install your distribution's Blender or point `BLENDER_BIN` at it. For a Baku world or film title, render on a supported machine and import the movie. Setup explains this limit. It still gets Chrome, Python and Words where needed.
- **Recording.** The [recording guide](recording.md#linux-and-windows) covers cursor capture, window occlusion, audio and permissions. Wayland uses PipeWire and the desktop portal. Its picker controls what can be shared. Global click highlighting is unavailable there. For an editable pointer use Motion. On Linux computer sound includes Crimson, so mute playback when recording. Windows and Linux use the editor's stop and discard controls.
- **Words.** Apple Speech remains the first choice on macOS 26 and later. If its language assets are unavailable, Crimson uses the local Whisper listener used by the other desktops. Whisper downloads the base model once. Timing and supported languages can vary. Optional provider transcription is separate.
- **Editing.** Use Ctrl and Alt in place of Command and Option. Motion, Export, Canvas, Compare takes, AI providers and Workshop use native Blood sheets on all three platforms. Fonts installed on only one computer can change the appearance of text. Install matching fonts to move a project between systems.
- **External programs.** Claude Code and Codex require separate installations and accounts. The Claude button appears when Crimson finds the executable. On Linux it also needs a terminal. Resolve needs its local scripting interface. Without it, export the FCPXML or EDL and import it by hand. A finished movie includes overlays the timeline file cannot represent.

## Before publication

Once a release is authorized, **publish the verified Mac build immediately**. Use the [Mac checks and notarization process](native-port.md#release-builds-on-trusted-machines). Publish the Mac ZIP, its matching FFmpeg and x264 sources, [license and build notes](../bridges/ffmpeg/README.md) and checksums on the release commit. Verify the GitHub and CDN downloads and test the live update on a disposable copy of the previous Mac app.

The signed Mac build stages its own `dist/Crimson-macOS-FFmpeg-sources.tar.gz` and `.sha256` file. Verify it with `(cd dist && shasum -a 256 -c Crimson-macOS-FFmpeg-sources.tar.gz.sha256)` and include that checksum line in the release’s `SHA256SUMS.txt`. The archive contains the notices, both source archives and the [offline rebuild recipe](../bridges/ffmpeg/README.md#rebuild-on-a-mac). Keep this attachment when the other platforms arrive. The first signed build after a recipe change or with an older cache recompiles the tools from checked sources. Ad hoc builds skip release packaging.

While Windows or Linux builds are pending, link to their last stable release and point the corresponding installer scripts at that version. Existing in-app updaters follow the shared Latest tag and may have to retry once their downloads are available. Never label an older binary as the new version.

The [Windows worker](windows-worker.md) produces an unsigned test ZIP. After the hosted desktop checks, Actions signs the launcher, CLI, Film renderer, FFmpeg, FFprobe and Whisper with Authenticode. It rebuilds the ZIP and installer from those signed files, signs `Crimson-Windows-x86_64-Setup.exe` and verifies every signature and timestamp. The release owner signs the final Windows ZIP and both Linux tarballs with [the update signer](../scripts/sign-release.blood) and distributes each matching `.sig`.

Verify the signed packages and test upgrades. Add them to the same release with `Crimson-FFmpeg-sources.tar.gz`, restore the matching install scripts, update the release notes and regenerate `SHA256SUMS.txt` for all files. Run **Publish** again to refresh the CDN and verify the downloads. Leave the verified Mac ZIP in place. Keep signing material outside the repository.
