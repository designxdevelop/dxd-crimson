# Cut a video

Clips sit in one row and close up by themselves. Voices, music and effects have tracks below, and whatever lies over the video has tracks above. Everything here can be undone.

## The timeline

Use Ctrl for Command (⌘) and Alt for Option on Windows and Linux. Right-click a clip to see its shortcuts. In a narrow window, **Inspect** opens the settings beside the selection.

- **Several clips at once.** Command-click adds a clip, Shift-click everything up to it, and a frame drawn over empty space selects what it touches. Then drag, copy or delete them together.
- **Trim.** Drag an edge, or press **Q** and **W** to cut the start or the end at the playhead. **S** splits.
- **Copies.** Hold Option and drag. ⌘C, ⌘X, ⌘V and ⌘D work, too.
- **Slip.** Hold Command and Option and drag to move what a clip shows, while the clip stays where it is.
- **Fades.** Point at a sound and drag the small handles in its upper corners.
- **On top.** Drag a clip up out of its row and it lies over the video. Drag it down and it goes back in. An empty upper track takes films and pictures, too. **Open in Motion** sets their size and place. Where three or more lie over each other they show as one bar, like *17 layers*. Click it to see them all, and the arrow in front of the track to fold them again.
- **Room.** Drag the upper edge of the timeline to make it taller. ⌘ and the scroll wheel zoom, **F** shows everything.
- A right-click has the rest. Delete with Shift closes the gap in the sound as well.

| Key | What it does |
| --- | --- |
| Space, J, K, L | Play, back, stop, faster |
| ← → | One frame, ten with Shift |
| ↑ ↓ | The cut before, the cut after |
| S, Q, W | Split, trim the start, trim the end |
| N, F, + − | Snapping, fit, zoom |

## Cut the words

Open **Words** and Crimson writes down what is said in your footage and voiceovers. Transcription runs on your computer for free. On macOS 26 or later, Crimson asks Apple Speech first. Windows, Linux and Macs without an available Apple language model use local Whisper. It downloads the speech model once. Your footage stays on your computer.

Select words as in any text and press Delete: they are gone from the video. **Remove ums** and **Shorten pauses** clean up a whole interview. **Add captions** puts the words on the picture, each one lit as it is said. The music goes on under your cuts.

An agent can do the same: "Cut this interview down to the part about the lighthouse."

## Takes

Film, AI pictures and worlds come out different every time. **3 more takes** makes three and says what they cost. The numbers above the clip's settings switch between all takes you have, and going back to one costs nothing.

To try a lot quickly, set **Takes per clip** in Ideas to 2, 3 or 4. From then on Crimson makes that many of every AI film and picture in this video at once, and every price it shows counts them all. Worlds are made once, because each one renders for a long time, and so is whatever an export still has to make. For agents and the command line it is `--takes 3`, or just say so.

For a hand-over to DaVinci Resolve, note that the [timeline file](exports.md#captions-and-resolve) holds the row of clips and the sound. What lies on top is only in a finished export.
