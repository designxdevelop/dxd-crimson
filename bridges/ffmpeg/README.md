# FFmpeg

`ffmpeg` and `ffprobe` in this folder of the app are [FFmpeg](https://ffmpeg.org) 9.1 with [x264](https://www.videolan.org/developers/x264.html). The Windows and Linux builds also include [x265](https://www.videolan.org/developers/x265.html) for 10-bit HEVC. They are programs of their own, under the GNU General Public License, version 2 or later (`COPYING.txt`). Crimson starts them and is not part of them.

The [Crimson repository](https://github.com/designxdevelop/dxd-crimson) includes `scripts/build-ffmpeg.sh` for Mac and `scripts/build-port-ffmpeg.sh` for Linux and Windows. The sources they were built from are attached to every [release](https://github.com/designxdevelop/dxd-crimson/releases). To use another FFmpeg, set `FFMPEG_BIN` to it.
