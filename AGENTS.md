This is a Blood package (`package.blood` + `.blood` files).
Run `blood guide` for syntax/laws, `blood guide std` for typed stdlib signatures, and `blood guide list` for all topics.
Run `blood check` and `blood test` after edits (both auto-sync disk).

## Verification loop

- **Fast inner loop:** `blood check && blood test --skip-tag slow` (or `./scripts/build.sh --fast`). Genuine multi-second tests are tagged `@tag("slow")`; run the full `blood test --slowest 15` before committing.
- **Model checking, properties & differential tests (`pkg/verify`):** `src/verify_models_tests.blood` (`Model<S, A>` + `explore` + `conform` + `ReachTracker` + `verify.breaks`) and `src/verify_props_tests.blood` (`verify.property` + `verify.compare` + native `(seed: u64, mut t: std.Tape)` fuzz targets).
- **VM fuzzing & FFI sanitizers:** `blood test -k 'fuzz:' --fuzz 5s` exercises coverage-guided VM fuzzing; `blood test --ubsan`, `blood test --asan`, and `blood test --guard` verify C/Obj-C FFI and native memory safety.
- **Exploratory desktop QA:** After building `bin/crimson`, run `python3 tests/test_qa_exploratory.py` (see [docs/qa-verification.md](docs/qa-verification.md) for implementation-blind QA and `cua-driver` GUI parity checks).

## Desktop feature parity

Keep Mac, Windows and Linux at feature parity. A new editor capability needs the same project data, controls, CLI and MCP behavior on every supported desktop. Use a native equivalent when an API is platform-specific. Document any remaining gap and the hardware actually tested.

For Film changes, test the packaged renderer on all three systems with `python3 tests/test_film_gpu.py --hardware` and run the [desktop checks](docs/platform-parity.md#local-film-rendering). A software Vulkan run covers the pipeline but cannot confirm hardware acceleration.

## Linux release builds

Use the release Mac’s local OrbStack context for both Linux architectures. Keep physical Linux machines for GPU checks. The release launcher falls back to hosted builders when a local target is unavailable. See [Linux on the Mac](docs/native-port.md#build-linux-on-the-mac).

## Trusted Windows release worker

Use an interactive terminal for the [release launcher](docs/windows-worker.md) when the release Mac has a local `crimson.windowsWorker` setting. Run its printed command on the matching trusted Windows machine and return the SHA-256 from that session after the transfer completes. Use `offline` when the worker is unavailable and `failed` when a build or test failed. Only the hosted signing workflow produces the Windows downloads. Never run a public pull request on a personal worker.

## Ship macOS first

When a release is authorized, publish the Mac build as soon as its own checks, Developer ID signing, Apple notarization and final ZIP verification pass. **Never wait for Windows, Linux or their CI jobs to ship a ready Mac build.** Publish the Mac download, matching sources and checksums, then verify the public download, CDN and in-app update.

Keep the previous stable downloads and install scripts usable for platforms still testing. Finish their checks independently, add their verified packages and signatures to the same release, refresh checksums and release notes, and run the CDN publish workflow again. Never distribute a local preview or an unsigned test build.
