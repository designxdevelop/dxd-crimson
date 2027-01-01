# Write a Bloodshot film in Crimson

`crimson film-code` compiles a local Blood source file, renders an MP4 and optionally adds it to a project's media library and timeline. Use it for custom geometry, shaders, motion or a whole sequence. For the built-in cast, sets and camera controls, use [Film shots](character-film.md). Those need no compiler.

**Only run code you have reviewed and trust.** A film is a native program with your account's permissions. The temporary build directory keeps your checkout clean. It provides no security isolation. Both the prepared engine and your source must be trusted. Crimson never runs a source file on project open, preview, export or an MCP call.

## Try the starter

The first command copies an editable example without compiling it. The orrery has a moving camera, two brass rings and an orbiting moon. Inspect and edit the file before you run it. The same commands work in a terminal or PowerShell.

```sh
crimson film-code --starter planet.blood
```

With the [development tools](#prepare-bloodshot-once) ready, create a new project and make a small first render.

```sh
crimson init "Observatory" --empty --id observatory --size 960x540 --fps 24
crimson film-code --trust-source --source planet.blood --out planet-01.mp4 --size 960x540 --fps 24 --set duration=2000ms --set samples=2 --set 'color=#158fa6' --project observatory --name "First orbit"
```

Open **Observatory** in Crimson. The timeline contains a media clip named **First orbit** at the rendered duration. The project keeps a copy of the movie. Keep the source separately for revisions. Every run needs a new output filename. Omitting `--project` writes just the MP4. If importing fails after a successful render, keep the MP4 and add it from the media library.

## Prepare Bloodshot once

Use a trusted, prepared copy of the [pinned release](../bridges/bloodshot/release.json). A standalone Bloodshot CLI installation may lack the compiler and source. The following commands **download** the checked archive and run upstream setup in a new folder. Review the release pin and [Anomaly’s setup instructions](https://github.com/anomalyco/bloodshot/blob/b132dcad7f8bea45515c06ccb0f9c93077aebb7c/docs/setup.md) first. Skip setup if you already have a prepared checkout.

### macOS and Linux

- **macOS** uses Metal. Install the Xcode Command Line Tools on an Apple silicon Mac.
- **Linux** uses the Vulkan driver and wgpu-native 29. Install Python 3, Bash, Clang with C23 `#embed` support, FFmpeg 8+ development files and the [Linux build dependencies](https://github.com/anomalyco/bloodshot/blob/b132dcad7f8bea45515c06ccb0f9c93077aebb7c/docs/setup.md#linux-headless). Put wgpu-native in `~/.local/opt/wgpu-29` or set `WGPU_HOME` to the absolute directory containing `include` and `lib`. For a specific compiler, set `BLOOD_CC` to the absolute path to Clang.

```sh
(
  set -eu
  base="$HOME/.local/share/bloodshot"
  mkdir -p "$base"
  test ! -e "$base/0.1.2"
  stage=$(mktemp -d "$base/setup.XXXXXXXX")
  cd "$stage"
  curl -fL --proto '=https' --proto-redir '=https' \
    https://codeload.github.com/anomalyco/bloodshot/tar.gz/b132dcad7f8bea45515c06ccb0f9c93077aebb7c -o source.tar.gz
  hash=a7f0d65193b975b359ac55098866c87fd40d8763f41e23095ef288e54e0fbc88
  if command -v sha256sum >/dev/null; then
    echo "$hash  source.tar.gz" | sha256sum -c -
  else
    echo "$hash  source.tar.gz" | shasum -a 256 -c -
  fi
  mkdir source
  tar -xzf source.tar.gz -C source --strip-components 1
  cd source
  unset BLOOD_BIN BLOOD_STD_STORE BLOOD_DB
  ./scripts/bloodshot setup
  cd ..
  mv source "$base/0.1.2"
)
```

### Windows x64

Install Git for Windows, LLVM 19+ and the Visual Studio C++ Build Tools with the Windows SDK. The [Windows setup](https://github.com/anomalyco/bloodshot/blob/b132dcad7f8bea45515c06ccb0f9c93077aebb7c/docs/setup.md#windows-x64-headless) prepares Blood, the SDK paths, FFmpeg and wgpu-native in `target\win`. Run these PowerShell commands in a new folder. Keep the prepared tree at the same location so its SDK paths stay valid.

```powershell
$ErrorActionPreference = 'Stop'
$source = Join-Path $HOME '.local\share\bloodshot\0.1.2'
if (Test-Path -LiteralPath $source) { throw 'Choose a new source directory.' }
$archive = New-TemporaryFile
Invoke-WebRequest -Uri 'https://codeload.github.com/anomalyco/bloodshot/tar.gz/b132dcad7f8bea45515c06ccb0f9c93077aebb7c' -OutFile $archive.FullName
if ((Get-FileHash -LiteralPath $archive.FullName -Algorithm SHA256).Hash -ne 'a7f0d65193b975b359ac55098866c87fd40d8763f41e23095ef288e54e0fbc88') { throw 'Archive digest mismatch.' }
New-Item -ItemType Directory -Path $source -Force | Out-Null
tar.exe -xzf $archive.FullName -C $source --strip-components 1
if ($LASTEXITCODE -ne 0) { throw 'Archive extraction failed.' }
Remove-Item -LiteralPath $archive.FullName
& "$source\scripts\windows-setup.ps1"
```

The Windows package includes Python and the DirectX Shader Compiler. To render a trusted film with Direct3D 12, set `$env:BLOODSHOT_WGPU_BACKEND = "d3d12"` in PowerShell. Crimson copies the matching `dxcompiler.dll` and `dxil.dll` beside the temporary film executable. You can also select `"vulkan"`.

For a source build without Crimson’s managed Python, set `CRIMSON_FILM_PYTHON` to the absolute path to a trusted `python.exe`.

### Check the renderer

For a different prepared folder, set `CRIMSON_BLOODSHOT_SOURCE` to its absolute path. Crimson checks the compiler pin and version, the revision of a Git checkout and the host file it adapts for your platform. This cannot authenticate a modified source tree. Crimson copies the engine, compiler and your source into a temporary directory. It uses the same Metal scheduling patch on Mac, full-resolution pose handling on Windows and Linux, and shader conversions on Linux as the packaged studio. The bridge performs no automatic installation.

On Apple silicon Macs, Crimson automatically enables Bloodshot’s Metal GPU OpenImageDenoise runtime (`BLOODSHOT_DENOISE=oidn`, `BLOODSHOT_DENOISE_QUALITY=high`) whenever Metal OIDN is bundled in `Crimson.app` or installed at `~/.local/opt/oidn`. Set `BLOODSHOT_DENOISE=off` to fall back to the built-in spatial à-trous filter.

On Linux and Windows, set `BLOODSHOT_GPU_INFO=1` to see the selected adapter. Windows selects Vulkan or Direct3D 12 automatically. Set `BLOODSHOT_WGPU_BACKEND` to `vulkan` or `d3d12` to choose one. Some materials and volumes require Bloodshot’s CPU tracer. Set `BLOODSHOT_TRACE=wgpu` to fail on those scenes instead of falling back, then check the adapter log to distinguish hardware from a software Vulkan driver.

## Author another film

Use a unique `namespace bloodshot.NAME` and a public `main()` that accepts Bloodshot's `--render`, `--size`, `--fps` and any controls you expose through `FilmParams`. The [starter](../examples/custom-film/scene.blood) shows how to declare parameters, add geometry to the scene once, then position instances for each frame. Its working directory is temporary. Use explicit absolute paths for any external media it loads.

- The default render is 1920×1080 at 24 fps. Choose even dimensions between 64 and 8192 and a whole frame rate between 1 and 120. The film and your machine may have additional limits.
- Repeat `--set NAME=VALUE` to pass a control through to the film. The starter supports `duration` (100 ms to 60 s), `samples` (1–64) and `color` (hex).
- The bridge checks the video stream, dimensions, frame rate and decodable frame count before publishing the result. Build and render failures leave existing movies and projects untouched.
- Use `--workspace DIR` for a different Crimson workspace. The output MP4 is ordinary media and travels with a collected project, including to platforms without the compiler.
