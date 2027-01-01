# Windows release builds on a trusted PC

The release Mac can send an export of the current GitHub `main` commit to a Windows PC using Taildrop. The operator starts the Windows build in a trusted session. Receiving a file never runs it. Neither machine needs a GitHub Actions runner. The Windows worker needs no GitHub account, SSH server or signing credentials.

## Run a release

1. In the release checkout on the Mac, set the PC’s Taildrop name once with `git config --local crimson.windowsWorker PC-NAME`. Confirm the route with `python3 ci/release.py --plan`.
2. Run `python3 -u ci/release.py` in an interactive terminal. The launcher prints the source digest and a PowerShell command. Run that exact command in the trusted Windows session. Mac and Linux checks continue independently.
3. The PC checks the private copy of the export, compiles both executables, runs the headless suites and unpacks the unsigned ZIP. It renders the three-shot reel, two independent pools and a 4096×2160 frame on both Vulkan and Direct3D 12. A software adapter or CPU fallback fails these checks.
4. After the transfer finishes, copy the SHA-256 from the Windows terminal into the Mac terminal. The launcher checks the returned ZIP against that digest, the requested commit, app version, updater key and Film files. It stages the ZIP in an unpublished GitHub draft. Actions checks the digest again before using it. Discard the temporary draft after the workflow imports it.
5. Verify the signed ZIP and installer using the [publication checklist](platform-parity.md#before-publication). The worker’s ZIP is unsigned and must never be distributed. The verified Mac release ships as soon as its own checks pass.

**If the worker is offline**, enter `offline` on the Mac. A missing transfer or an invalid ZIP selects a clean hosted build. **If a test fails**, enter `failed`. The launcher stops before dispatch. Resolve the failure and run again with a fresh export.

**If delivery fails after the tests pass**, the worker prints a retained ZIP path and SHA-256. Check the Mac’s Downloads folder for that exact file and digest first. If it is missing, run `tailscale file cp "PATH-PRINTED-BY-WORKER" RELEASE-MAC:` on the PC using the same destination as the original command. Enter the original digest on the Mac when the file arrives. Delete the retained copy after the Mac verifies it. A failed build or test produces no transferable ZIP.

For separate sessions, use `python3 ci/release.py --prepare-windows PC-NAME` to send the export without dispatching. After the Windows command succeeds, use `python3 ci/release.py --windows-zip PATH --windows-sha256 DIGEST` on the Mac. Use the digest from the trusted console. A noninteractive invocation without an explicit package uses the hosted Windows build. Use `--hosted` for an entirely hosted run.

Public pull requests run on hosted infrastructure. Interactive tests that move the pointer, open dialogs, exercise the installer or replace an app stay on disposable Windows runners. Azure signing stays in the GitHub `windows-release` environment.

## Prepare a PC

Use Windows x64, PowerShell 7.4+, Python 3.12+, Git for Windows, the Blood compiler pinned in `package.blood`, LLVM with lld, the Windows SDK and MSVC with its redistributable. Install Tailscale on both devices with file transfers enabled. The release Mac reads the returned file from its Downloads folder.

The worker uses a local cache to avoid rebuilding shared dependencies for every release. To initialize a new cache, start from a clean, trusted checkout and the [Windows toolchain](native-port.md). Run `scripts/windows-build-deps.ps1`, `scripts/build-port-ffmpeg.sh` under MSYS2 UCRT64, and `python scripts/build-speech.py`. Create the `bin` folder before the speech build.

```powershell
$cache = "$env:LOCALAPPDATA\CrimsonBuild\win-x64-v1"
python ci/local_windows.py --record-inputs $cache
Copy-Item ci/start-windows-worker.ps1 $cache
New-Item -ItemType Directory "$cache\downloads"
```

- Set up `Enter-CrimsonBuild.ps1` inside that folder. It should set `$env:CRIMSON_WINDOWS_INPUTS = $PSScriptRoot` and configure the compiler paths for the current process. For portable MSVC tools set `CRIMSON_VS_ROOT` to the directory containing `VC`. Point `BLOOD_STD_STORE` and `BLOOD_PKG_CACHE` at the pinned standard library and package cache. Populate the cache from a trusted connected checkout with `blood pkg fetch` when the lockfile changes. Include `sounds` from Blood Sound v0.2.0. Verify `blood pkg fetch --offline` from a clean export before going offline. Set `CRIMSON_TEST_MODEL` to a local copy of the verified Whisper `ggml-base.bin` for the transcription tests.
- The return transfer uses `C:\Program Files\Tailscale\tailscale.exe` even when the compiler has its own `PATH`. For a different installation, set `CRIMSON_TAILSCALE_BIN` to the absolute executable path in the same environment script.
- Place the pinned Bloodshot source archive (`bloodshot.tar.gz`), DirectX shader compiler (`dxc.zip`), `rcedit-x64.exe` and embedded Python ZIP in `downloads`. Use the filenames, source URLs and hashes in [the release pin](../bridges/bloodshot/release.json), [Film build](../scripts/build-windows-bloodshot.ps1) and [packager](../scripts/package-windows.ps1). The upstream Blood, wgpu and zlib archives can be cached there under their original names. The original hash checks still apply.
- The inventory covers the FFmpeg SDK, FFmpeg, speech and text dependencies, the audio fixture and their build recipes. When a recipe changes, rebuild the affected dependencies and record a fresh cache in a new directory. Preserve the previous cache until the replacement passes.

The checked-in launcher never changes system settings or starts a service. To stop requesting local Windows builds, remove the checkout setting with `git config --local --unset crimson.windowsWorker`.
