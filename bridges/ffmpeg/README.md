# FFmpeg

`ffmpeg` and `ffprobe` in this folder of the app are [FFmpeg](https://ffmpeg.org) 9.1 with [x264](https://www.videolan.org/developers/x264.html). The Windows and Linux builds also include [x265](https://www.videolan.org/developers/x265.html) for 10-bit HEVC. They are programs of their own, under the GNU General Public License, version 2 or later (`COPYING.txt`). Crimson starts them and is not part of them.

The [Crimson repository](https://github.com/designxdevelop/dxd-crimson) includes `scripts/build-ffmpeg.sh` for Mac and `scripts/build-port-ffmpeg.sh` for Linux and Windows. The sources they were built from are attached to every [release](https://github.com/designxdevelop/dxd-crimson/releases). To use another FFmpeg, set `FFMPEG_BIN` to it.

## Rebuild on a Mac

Download `Crimson-macOS-FFmpeg-sources.tar.gz` from the same release as the Mac ZIP. Verify it against that release’s `SHA256SUMS.txt`. On an Apple silicon Mac with the Xcode Command Line Tools, run the following from the download folder.

```sh
tar -xzf Crimson-macOS-FFmpeg-sources.tar.gz
cd Crimson-macOS-FFmpeg-sources
shasum -a 256 -c SHA256SUMS.txt
./scripts/build-ffmpeg.sh --offline
```

The script uses the two archives under `source/` and writes the rebuilt tools under `bridges/ffmpeg/`. It does not fetch sources or use cached tools. The build targets macOS 15 or later and links Apple’s system zlib, VideoToolbox and AudioToolbox. FFmpeg’s configure step uses the local static x264 library. The exact edit to configure is in the script. The separate `Crimson-FFmpeg-sources.tar.gz` contains the Windows and Linux recipe and its additional libraries.
