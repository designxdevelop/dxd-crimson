# Write a Bloodshot film in Crimson

On an Apple silicon Mac, `crimson film-code` compiles a single local Blood source file, renders an MP4 with Metal, and optionally copies it into a project's media library and appends it to the timeline. Use this for custom geometry, shaders, motion, simulation or a whole sequence that you want to author in Blood.

**Only run code you have reviewed and trust.** A film is a native program with your account's permissions. The temporary build directory keeps your checkout clean. It provides no security isolation. Both the prepared engine and your source must be trusted. Crimson never runs a source file on project open, preview, export or an MCP call.

## Try the starter

The first command copies an editable example without compiling it. The orrery has a moving camera, two brass rings and an orbiting moon. Inspect and edit the file before you run it.

```sh
crimson film-code --starter "$PWD/planet.blood"
```

With the [development tools](#prepare-bloodshot-once) ready, create a new project and make a small first render.

```sh
crimson init "Observatory" --empty --id observatory --size 960x540 --fps 24
crimson film-code --trust-source --source "$PWD/planet.blood" \
  --out "$PWD/planet-01.mp4" --size 960x540 --fps 24 \
  --set duration=2000ms --set samples=2 --set 'color=#158fa6' \
  --project observatory --name "First orbit"
```

Open **Observatory** in Crimson. The timeline contains a media clip named **First orbit** at the rendered duration. The project keeps a copy of the movie. Keep the source separately for revisions. Every run needs a new output filename. Omitting `--project` writes just the MP4. If importing fails after a successful render, keep the MP4 and add it from the media library.

## Prepare Bloodshot once

Install the Xcode command line tools and use a trusted, prepared copy of the [pinned release](../bridges/bloodshot/release.json). A standalone Bloodshot CLI installation may lack the compiler and source. The following commands **download** the checked archive and run upstream setup in a new folder. Review the release pin and setup scripts before installation. Skip this step if you already have a prepared checkout.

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
  echo 'a7f0d65193b975b359ac55098866c87fd40d8763f41e23095ef288e54e0fbc88  source.tar.gz' | shasum -a 256 -c -
  mkdir source
  tar -xzf source.tar.gz -C source --strip-components 1
  cd source
  unset BLOOD_BIN BLOOD_STD_STORE BLOOD_DB
  ./scripts/bloodshot setup --no-oidn
  cd ..
  mv source "$base/0.1.2"
)
```

For a different folder, set `CRIMSON_BLOODSHOT_SOURCE` to its absolute path. The command checks the compiler pin, the Metal host header and, for a Git checkout, its revision. It does not authenticate a modified source tree. It copies the engine, compiler and your source into a disposable directory, applies the same Metal scheduling patch as Crimson Studio, and compiles there. The bridge performs no automatic installation.

## Author another film

Use a unique `namespace bloodshot.NAME` and a public `main()` that accepts Bloodshot's `--render`, `--size`, `--fps` and any controls you expose through `FilmParams`. The [starter](../examples/custom-film/scene.blood) shows how to declare parameters, add geometry to the scene once, then position instances for each frame. Its working directory is temporary. Use explicit absolute paths for any external media it loads.

- The default render is 1920×1080 at 24 fps. Choose even dimensions between 64 and 8192 and a whole frame rate between 1 and 120. The film and your machine may have additional limits.
- Repeat `--set NAME=VALUE` to pass a control through to the film. The starter supports `duration` (100 ms to 60 s), `samples` (1–64) and `color` (hex).
- The bridge checks the video stream, dimensions, frame rate and decodable frame count before publishing the result. Build and render failures leave existing movies and projects untouched.
- Use `--workspace DIR` for a different Crimson workspace. The output MP4 is ordinary media and travels with a collected project, including to platforms without the compiler.
