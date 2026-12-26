# Export a cut

Choose **Canvas** to change the project's working size or frame rate. **Export** sets the size and encoding for an individual delivery. Use **Motion** to adjust the crop or position for one aspect ratio before making several versions.

| What you need | Format | Color | Notes |
| --- | --- | --- | --- |
| Web or social clip | H.264 MP4 | SDR | Start at 1920 × 1080 or 1080 × 1920 |
| 4K HDR playback | HEVC Main 10 | PQ or HLG | Set 3840 × 2160 for UHD widescreen |
| Editing master | ProRes 422 HQ MOV | SDR, PQ or HLG | Allow space for a larger file |
| Graphics with transparency | ProRes 4444 MOV | SDR, PQ or HLG | Enable alpha or render graphics only |
| Individual frames | PNG sequence | SDR | Supports transparency, no audio |

For several versions, add each configuration to the batch. You can render up to 12 versions of one cut. Save a preset to reuse a configuration. The project keeps its exports in `exports/`. **Copy to folder…** in the desktop app creates a new folder for the last batch and any available subtitle and timeline files, keeping earlier copies intact.

A final movie needs every linked sound that plays in the cut. If a file is missing, Crimson names it and stops the batch before replacing the previous master. Restore it, use **Find** in Media, remake a generated sound or mute the track. Drafts, PNG sequences and graphics-only deliveries can proceed without the sound. If an automatically placed voice runs past the picture, shorten the line, adjust its position or extend the edit.

## Check the export

When a movie finishes, open **Export** and look under the last export. Select a time to seek to that point in the edit. Crimson checks each movie in a batch. A check runs locally, and an unavailable decoder or a failed check leaves the saved movie intact. A PNG sequence skips these checks.

- A **freeze** marks at least 0.75 seconds with little picture change. A still title or a pause at the end of a shot can be intentional.
- A **flash** marks repeated alternating jumps in the overall picture brightness. Local changes in just one area can be missed. Use a dedicated accessibility review if you need one.
- An **audio peak** marks a short interval near full scale. Listen to that section for distortion.

Review covers up to one hour of each movie and lists up to 12 intervals per category. The summary reports any omissions. You can run the same check independently with `crimson review movie.mp4 --json`.

## Sizing and color

- The `4k` shortcut sets the short edge to 2160 pixels, preserving the aspect ratio. Specify `3840x2160` to force that exact size. Use even dimensions from 64 through 8192 and at most 35,389,440 pixels per frame. H.264 is limited to 4096 per side and 9,437,184 pixels. Actual hardware limits vary.
- Use an integer frame rate from 1 through 240, or select 23.976, 29.97 or 59.94 for the corresponding exact fractional rate. The export clock can differ from the edit clock.
- H.264 and HEVC accept a quality preset or a bitrate from 1 to 500 Mbps. For quick reviews, start with a small SDR draft.
- SDR colors keep their numbers. A brand color, a photo and a clip come out as they went in, and wide-color photos from a phone are converted to match.
- Choose PQ or HLG with HEVC or ProRes to carry HDR. Preserve the original color metadata on imported media. Native screen recordings are SDR. Output size and transfer function cannot restore missing source detail. Check the finished file on an HDR display.

## Captions and Resolve

1. In Motion, choose **Text → Import SRT or VTT…** and apply your edits. For transcription, export a movie with speech first, then choose the explicit Zen audio upload in Export. [Provider limits and costs](providers.md) apply.
2. Export an SRT for editable subtitles in Resolve. The file carries timing and text. Keep a rendered version if you need the exact typography or word animation.
3. Import the timeline and SRT separately into Resolve. Check the start time and frame rate against the cut. Use a clean picture when adding a separate subtitle track, so visible Motion captions do not appear twice. A flattened master preserves effects that a timeline interchange file cannot represent. The FCPXML and the EDL hold the row of clips and the sound, not the layers and films on top of it. A clip that fades in is a cut in the FCPXML and the EDL: add a cross dissolve of the same length in Resolve, or use the master.

## Command line

These examples use the [sample study](../examples/motion-study/create.py). Run one command at a time from the same workspace.

```sh
crimson assemble motion-study --size 3840x2160 --rate 29.97 --codec hevc --color-space pq
crimson assemble motion-study --aspect 9:16 --size 1080p --codec h264 --mbps 12
crimson assemble motion-study --codec prores4444 --graphics-only
crimson assemble motion-study --preset "4K HDR"
crimson assemble motion-study --batch
```
