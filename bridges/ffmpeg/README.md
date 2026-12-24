# FFmpeg

`ffmpeg` and `ffprobe` in this folder of the app are [FFmpeg](https://ffmpeg.org) 9.1 with [x264](https://www.videolan.org/developers/x264.html). They are programs of their own, under the GNU General Public License, version 2 or later (`COPYING.txt`). Crimson starts them and is not part of them.

`scripts/build-ffmpeg.sh` in the [Crimson repository](https://github.com/designxdevelop/dxd-crimson) builds them. The sources they were built from are attached to every [release](https://github.com/designxdevelop/dxd-crimson/releases). To use another FFmpeg, set `FFMPEG_BIN` to it.
