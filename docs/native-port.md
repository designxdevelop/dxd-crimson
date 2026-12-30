# The native side on Linux and Windows

Crimson is written in Blood. What it wants from the system is C behind one list of functions, `extern service Av` in `src/player.blood`. On a Mac `native/*.m` fulfils it with Apple's frameworks, on Linux and Windows `native/port/*.c` does. [ARCHITECTURE.md](../ARCHITECTURE.md#linux-and-windows) says which file does what, `native/port/port.h` lists what they do for each other.

## How it is built

`package.blood` names the C files and libraries of each system. Blood compiles and links them into the one program that is the editor, the command line and the MCP server.

- **Media.** The `ffmpeg` and `ffprobe` programs read and write every file, from the packaged `bridges/ffmpeg` folder, a configured `FFMPEG_BIN` or the PATH. Pictures and sound come and go through pipes as plain numbers, and everything in between happens in `native/port`. The reader counts on exactly one picture for every time that ffmpeg prints, so ffmpeg must not repeat any: any version from 4.4 on should do, and the color test is worth a run with a new one.
- **Film.** The Film renderer runs in a separate process. The Linux and Windows packages supply wgpu and their own replaceable FFmpeg libraries. The driver comes from the system. The editor, CLI and MCP use the same executable. See [build details](../bridges/bloodshot/README.md#build-on-windows-and-linux).
- **Linux.** The program uses the system's FreeType, HarfBuzz, Fontconfig, Wayland and X11 libraries, and brings wgpu-native along for the window. GLib, PipeWire and what else not every desktop has is opened while it runs, so that Crimson starts without them.
- **Windows.** FreeType and HarfBuzz are inside of the program. Everything else is a part of Windows, but for the C runtime, which lies beside the program. `Crimson.exe` and `bin\crimson.exe` are the same program, the first with a mark that keeps Windows from opening a console for it.
- **`BLOOD_CC`.** `scripts/blood-cc` and `scripts/blood-cc.c` match Blood's CPU targets for the native port. The Windows wrapper also handles the SDK's `wchar.h` intrinsics for `desktop_win.c`. Blood 0.0.25 keeps the 0.0.24 mouse handling on Windows, X11 and Wayland. The native hosts compile unchanged.

### Linux

In a container with AlmaLinux 9, the oldest system that it supports (glibc 2.34):

```sh
scripts/linux-build-deps.sh                     # libraries, wgpu-native and Blood
export BLOOD_CC="$PWD/scripts/blood-cc"
blood pkg fetch && blood check && blood test
mkdir -p bin && blood build --release dxd_crimson.main -o bin/crimson
scripts/build-port-ffmpeg.sh
python3 scripts/build-speech.py
scripts/build-linux-bloodshot.sh
scripts/package-linux.sh                        # dist/Crimson-Linux-<arch>.tar.gz
```

### Windows

With Visual Studio's C++ tools, LLVM, vcpkg, Python 3, CMake, MSYS2 UCRT64 and [Blood](https://blood-lang.org/) installed, run the Windows build from PowerShell 7.

```powershell
scripts\windows-build-deps.ps1                  # FreeType and HarfBuzz
clang scripts/blood-cc.c -o scripts/blood-cc.exe
$env:BLOOD_CC = "$pwd\scripts\blood-cc.exe"
blood pkg fetch; blood check; blood test
mkdir bin; blood build --release dxd_crimson.main -o bin/crimson.exe
# Run scripts/build-port-ffmpeg.sh in MSYS2 UCRT64 first. See the Windows job for build dependencies.
python scripts/build-speech.py
scripts\build-windows-bloodshot.ps1
scripts\package-windows.ps1                     # dist\Crimson-Windows-x86_64.zip
scripts\build-installer.ps1                     # requires Inno Setup 6
```

CI produces unsigned test builds. The release owner signs both Windows entry points after setting the icon and version, then signs the installer. No private signing material goes into CI.

## How it is tested

`.github/workflows/build.yml` runs these tests and keeps the pictures and films that they make. Public pull requests run on Blacksmith. Release builds can use the [trusted desktop workers](#release-builds-on-trusted-machines). Pull requests run x64 Linux checks. Changes to Film or its packaging also build the Mac and Windows apps and verify the bundled renderer. A change confined to Blood source, packaged prompts and version metadata can skip the independent C and JavaScript player harness. A change confined to that harness runs just its checks. Shared and unknown paths run both. On main, CI can reuse a successful same-repository PR result only when the merged file tree matches the tested tree. Missing proof runs the Linux checks again.

For routine testing, **Run workflow** runs all x64 Linux checks. For Windows and Linux releases, select **Run all platforms and distributions** or push the release candidate with `git push -f origin HEAD:refs/tags/test-build`. Requesting Windows signing also runs the full suite. Use artifacts from the release commit. [Publish macOS independently](#release-builds-on-trusted-machines).

| Test | What it looks at |
| --- | --- |
| `blood test` | The program itself, without a window and without ffmpeg |
| `python3 tests/test_color.py` | Films and photos in SDR, PQ and HLG, number by number, as on the Mac, and that every picture of a film comes at its time |
| `python3 tests/test_studio.py` | The command line and local automation API |
| `python3 tests/test_capture.py` | Records a real screen and looks at the film. With `--wayland`, a private Sway display through its portal and PipeWire |
| `python3 tests/test_update.py` | Updates, with a server and a key of its own |
| `tests/test_linux.sh ARCHIVE` | Installs the package on a fresh system, draws the window, makes a video, and runs the tests of colors, Studio, keys and captions with the bundled FFmpeg |
| `tests/test_window.ps1` | The window on Windows with keyboard, mouse, file dialogs and right-click menus |
| `tests/test_window.py` | X11 and Wayland window sizes, multi-selection, clip menus, Claude launch, pause and split, SIGTERM and process cleanup |
| `tests/test_words_port.py` | Real local transcription, cached timestamps, a text cut, a pause, captions and a second listen to the export |
| `tests/test_films.py` | Local stand-ins for film generation, chat with a clip, multiple takes and sound effects |
| `tests/test_windows.ps1 ARCHIVE` | Installs the package for a new user, makes a video, opens the window, removes it |

`ci/creative.py` sets up the tools, lists them through MCP and films a loopback website. CI renders no 3D. Before a release run `python3 ci/creative.py bin/crimson out --3d` on a computer with a graphics card. It also renders a title through MCP and exercises Blender and Baku. The tests use stand-ins for the paid services and for Resolve when it is absent.

`crimson app --headless-render FILE.png` draws the window into a file, without a screen.

## What it needs to run

- **A processor with AVX2.** Released Blood programs need x86-64-v3: Intel from Haswell (2013), AMD from Zen on. On ARM they need ARMv8.2 with dot product, so a Raspberry Pi 5 but not a 4. An older processor ends the program at once, on Windows with the code `0xC000001D`. The command-line installers check the binary or CPU. The Windows installer checks [AVX2 support](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-isprocessorfeaturepresent) before copying files on Windows 10 version 2004 and later.
- **A graphics driver for the window.** On Linux that is one for Vulkan. Mesa's software driver, llvmpipe, does without a graphics card, but wgpu cannot draw on it where it offers no 16-bit floats (F16), as with older versions of Mesa on some processors: the window opens and stays empty. Commands, agents and exports work there all the same. `tests/test_linux.sh` notices by the size of its picture of the window.

## When a library changes

The versions are in `scripts/linux-build-deps.sh`, `scripts/package-windows.ps1` and `package.blood`, those of FreeType and HarfBuzz come from vcpkg. `THIRD-PARTY-NOTICES.txt` lists what the packages contain and goes into both. With a new wgpu-native its list of Rust crates changes too: `cargo tree --locked -e normal --target x86_64-unknown-linux-gnu` in the sources of that version prints it.

## The rules of the Mac's pictures

A project looks the same on all three systems. The Mac leaves the drawing to Core Image, Core Text and AVFoundation, so their results were measured, and `native/port` does the same sums. Change them only together with the Mac.

### Colors (`color.c`)

- Work happens in linear light with Rec.2020 primaries, multiplied with alpha. 1 is SDR white, 203 nits. Fades and blending happen in that light too.
- SDR is read and written with the curve of sRGB, straight on below 0, whatever curve the file names. So numbers that nobody changes come out as they went in.
- HLG has its peak at 1000 nits. Its scene light is multiplied by 1000/203 · ((max + Y)/2)^0.2, with the brightest channel and Y in the file's own primaries. The way back takes the power −1/6 of the same mean.
- The peak of a PQ film is its MaxCLL, else that of the screen it was made on. Only values from 203 to 10000 nits count, otherwise it is 10000.
- Brighter pictures are brought down like Core Image's `CIToneMapHeadroom`: one gain for all three channels, from the brightest. For SDR, with s = min(log2(peak/203), 3), white goes to w = 1 − 0.65 · s/3 and p = s/30. Up to white the gain is min(w · x^−p, 1). Above it a quadratic curve leads to the peak, with its control point at x = 1 + (0.65 + 0.7p)(1 − w)/w and y = w + (0.65 + 0.2p)(1 − w).
- What was HDR then becomes SDR numbers by the curve of a Rec.709 screen: light^(1/2.4).

### Films and photos (`media.c`)

- The clock of a QuickTime film begins at 0, even when its first picture comes later.
- A film that does not say its colors has the matrix of Rec.601 and the primaries of SMPTE C up to 704 × 576, else those of Rec.709. ProRes counts as saying nothing as soon as one of its three tags is missing. Photos and Motion JPEG have the matrix of Rec.601.
- The Mac's H.264 decoder hands out the colors of 8-bit 4:2:0 films a quarter of a row lower: each row is (3 · itself + the next)/4, in the way the file lies, before it is turned.
- Lengths are stored in whole milliseconds, rounded down, and trims rounded up. The frames are found again by rounding up.
- With a change of speed, the way into the film is the area below the curve of the speed.

### Drawing (`motion.c`)

- A picture is halved for as long as it is drawn at less than 7/16 of its size. Then the four nearest pixels are mixed. A color sample of a film (Cb, Cr) counts for the middle of the pixels it covers, whatever the file says.
- A picture is placed as if it ended at whole pixels, but its edges lie where they are, one pixel soft.
- What lies below a camera is drawn where the camera shows it, so a move into a picture keeps its detail.
- Blur: a pixel's weight is what a Gaussian curve holds between its edges, out to 3.2 sigma. Above 6 pixels of sigma it works on means of 2 × 2, 4 × 4 and so on. A blur of 1 is a thousandth of the canvas height. Only a picture that fills the canvas goes on beyond its edge, all others fade out.
- Effects come in this order: exposure (2^x), saturation (around .2125 R + .7154 G + .0721 B), contrast around 0.5 and brightness, blur, glow, vignette, grain.
- Glow is a blur of 2 % of the canvas height, laid over where it is brighter.
- Vignette is (1 − d²)^(4 · amount), with d = 1 at 1.5 times the shorter side from the middle. With blur or glow its frame grows by 3 sigma − 0.5, rounded up.
- Grain is a fixed field of 1024 × 1024 random numbers, drawn at 2/5 of its size and counted from the bottom. It moves by 571 and 631 pixels 24 times a second. It multiplies by 1 + amount/2 · (g − 0.5).
- The soft edge of an elliptic mask is that of a stretched circle. Drawn ellipses are the cubic curves of Core Graphics, which lie a little outside of the true shape.
- Artwork of up to one megapixel is drawn at twice its size, at most 8192 pixels long and 16 megapixels large.

### Type (`type.c`)

- A glyph is drawn wider and higher than its outline by the smaller of 0.6 pixels and 0.0316 times its size, to the right and up. Its baseline lies on whole pixels, and so does its left edge, but for fractions when it is small.
- Ascent, descent and gap of a line are rounded one by one.
- Text that does not fit into its box shrinks by the root of box height/text height, but by at least 6 %, and up to nine times, until it does.
- Nunito Sans stands in for the system's typeface. Other fonts come from the system, so a film with Helvetica looks different where there is none.

### Output (`render.c`)

- Brightness is written as 16 + 219 · Y and colors as 128 + 224 · C, times four with 10 bits, then rounded. A color sample is the mean of the pixels it covers.
- Bits per pixel: 0.042 draft, 0.085 standard, 0.16 high, 0.32 maximum, and three quarters of that for HEVC. The peak rate is twice as high.
- A film of fewer than 6 pictures gets no B-frames, which could be lost when it is copied into the final file.
- The measurements of a PQ film are passed on only when it is delivered as it is. Once something is cut, graded or laid over it, they no longer describe it.
- A fade counts from the middle of a frame: the first one shows a little of the new clip, the last one a little of the old.

### Release builds on trusted machines

Run `python3 ci/release.py --plan` to check availability, then `python3 ci/release.py` from a trusted checkout on the release Mac. The command exports the current GitHub main commit and runs local validation before dispatching the full release workflow.

**Ship macOS as soon as it passes.** The launcher prints `mac validation passed` independently while Linux can still be running. Build the same commit with Developer ID, notarize and staple it, then unpack the final ZIP and verify its signature, version and Gatekeeper acceptance. The test app itself has an ad-hoc signature and must never ship. Follow the [publication steps](platform-parity.md#before-publication) immediately, without waiting for the launcher to exit or for another platform's CI.

- A Mac with Blood, CMake, npm, FFmpeg and Xcode runs the Mac checks. Installed Resolve is hidden from the offline export test.
- With OrbStack running, the Mac builds Linux x64 and ARM64 in separate AlmaLinux 9 containers. The x64 job also runs the offline fixtures. After checking the packages, the launcher runs the player and both Linux recorders in OrbStack and sends a single bundle through a temporary GitHub draft. Discard the unpublished `stage-…` draft after Actions imports the bundle.
- An optional [Windows worker](windows-worker.md) compiles the app and Film renderer, packages both and tests the ZIP on Vulkan and Direct3D 12. Its output goes to a temporary draft for signing. Discard that draft after the workflow imports the package.
- Blacksmith runs the Linux distribution and window tests, Windows recorder, installer and desktop tests, Authenticode signing and publishing. Public pull requests never contact a personal machine.

If a machine or image is unavailable, a transfer fails or a package build times out, Blacksmith builds the affected package. Each Linux architecture can fall back independently. A failed test stops the launcher. If the release Mac itself is offline, use **Run workflow** with **Run all platforms and distributions** from any device. Leave all local verification fields blank. The `--hosted` flag selects the same hosted path from the command line.

#### Build Linux on the Mac

Start OrbStack and check `python3 ci/release.py --plan`. On Apple silicon, OrbStack runs ARM64 natively and translates x64. The launcher addresses the local `orbstack` Docker context directly. It leaves the selected Docker context alone.

For a Linux-only rehearsal, run `python3 -u ci/release.py --prepare-linux /tmp/crimson-linux-test` with a new output directory. The command builds the current GitHub `main` commit and writes the two unsigned packages, matching media sources and speech fixture. It skips the separate media checks and never uploads, signs or dispatches. Use a separate directory for each run.

The first run builds the compiler and media images. Docker caches the tools by architecture, compiler version and build scripts. App version bumps reuse those layers. Each build gets a clean Linux filesystem and the public updater key. Source, private signing keys and the Mac home directory stay out of the image cache.

For a release with a verified local x64 package, the launcher runs the player, X11 recorder and Wayland recorder one at a time after the builds. Each gets a fresh offline container without host mounts. X11 records only Xvfb with Openbox, using the package’s FFmpeg and ffprobe. Wayland records only a headless Sway display through the portal. Neither has access to the Mac desktop.

A missing toolchain or container startup failure sends the affected suite to Blacksmith. A failed or timed-out media test stops the release before staging. Only a release dispatch on `main` can reuse these checks. Actions verifies the draft digest and the commit for each suite, then compares the final x64 package digest before reusing X11 recordings. Missing evidence runs that suite on Blacksmith. The recordings and Wayland service logs keep their usual `test-recorder-Linux` and `test-recorder-Wayland` artifact names.

For Film changes, copy the verified x64 package to a Linux machine with a physical GPU and run the [hardware check](platform-parity.md#local-film-rendering). The Linux machine only needs to run the package and tests. The containers do the compilation.
