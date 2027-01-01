# Cut a video

Clips sit in one row and close up by themselves. Voices, music and effects have tracks below, and whatever lies over the video has tracks above. Everything here can be undone.

## The timeline

Use Ctrl for Command (⌘) and Alt for Option on Windows and Linux. Right-click a clip to see its shortcuts. In a narrow window, **Inspect** opens the settings beside the selection.

- **Several clips at once.** Command-click adds a clip, Shift-click everything up to it, and a frame drawn over empty space selects what it touches. Then drag, copy or delete them together.
- **Nudge.** Press ⌘← or ⌘→ to move the selected sounds and overlays one frame earlier or later. Hold Shift for ten frames. To move a video independently, drag it up out of the main row first.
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
| ⌘← ⌘→ | Nudge selected sounds and overlays one frame, ten with Shift |
| ↑ ↓ | The cut before, the cut after |
| S, Q, W | Split, trim the start, trim the end |
| N, F, + − | Snapping, fit, zoom |

## Cut video on beats

Choose the sound with the clearest pulse. A drum track works well. Beat detection runs locally on just the trimmed part of the clip.

1. Select the audio clip and click **Detect beats** in its inspector or above the timeline. For a local instrument or drum clip, Crimson uses the score's quarter notes, including rests and repeats.
2. Play or scrub the timeline. The small ticks under the ruler mark beats. Lines on the video track show the proposed splits. Click the timecode to go to the displayed cut, or use the arrows to review the others.
3. Set **Cut every** to 1, 2, 4 or 8 beats. **First beat** chooses where to start counting in that interval. **Cut offset** moves all proposed cuts up to one second earlier or later, one frame at a time. **Skip** omits one beat and **Restore** brings it back.
4. Click **Apply** to split the main video track into separately editable pieces. Their order and playback timing stay the same. Sounds, overlays and existing markers stay in place. One **Undo** removes all the splits.

**Snap to beats** starts off. Turn it on to line up the playhead and clip drags with the original beat ticks while **Snap** is enabled. Moving an existing sound is always a separate edit. The cut offset only moves the lines.

While reviewing other clips, use **Beat cuts** above the timeline to return to the sound. Close the preview with **×** to clear the ticks, cut lines and snap targets. Moving, trimming or replacing the source also clears the preview. Nothing from the preview is saved.

For recordings, choose up to 30 minutes with at least four clear beats. The detector looks for a pulse around 60–200 BPM and marks measured hits, leaving gaps in quiet passages. Use **0.5× / 1× / 2×** to resolve half-time or double-time tempo ambiguity. Existing cuts, pieces shorter than two frames and cuts that would shorten a fade are excluded. Skipped beats remain visible as faint shortened ticks so they are easy to restore. If more than 1,024 cuts fit, increase the interval or shorten the selection.

## Timing, Look, Frame and Audio Mixer (2.4 & 2.5)

Selecting a shot opens four cohesive inspector tabs — **Clip**, **Timing**, **Look** and **Frame** — keeping the default **Clip** tab clean while showing clickable badges only for active edits.

- **Timing** — Apply multi-point speed-ramp presets (`Normal`, `Slow 50%`, `Slow 25%`, `Fast 2×`, `Ramp in`, `Ramp out`, `Speed bump`, `Hero slow`, `Freeze end`), step and edit individual curve points, toggle **Reverse**, **Fit length** to source frames, or **Reset**.
- **Look → Transition** — Apply real compositor transitions (`Cut`, `Fade`, `Dip black`, `Dip white`, `Wipe left`, `Wipe right`, `Wipe up`, `Slide left`, `Slide right`, `Zoom blur`), adjust duration and easing, and use **Loop cut** to audition the cut continuously.
- **Look → Color** — Adjust exposure, contrast, saturation, temperature, tint, shadows and highlights; pick starter 3D `.cube` LUTs with intensity (`50%`, `75%`, `100%`); or **Match color** to another shot.
- **Look → Effects** — Apply copy-on-apply effect presets (preserving speed ramps and framing), save the current shot as a reusable preset, or clear effects.
- **Frame → Reframe** — Run offline saliency **Auto-reframe** for `9:16`, `1:1`, `4:5` or `16:9` with internal scene-cut snapping and edge-safe framing keyframes.
- **Frame → Track** — Track a moving subject into a `null` rig layer and add a tracked callout; layers also offer **Follow track** shortcuts in the layer inspector.
- **Frame → Mask** — Run offline **Remove background** (Vision on macOS with FFmpeg fallback), add **Title behind subject**, or apply chroma green/blue, luma, and linear wipe masks with invert and clear.
- **Audio, Sections & Mixer** — Adjust per-clip **Pan** (`L50 | C | R50`, `−10 / +10`), **Repeat ×2** linked loops (local music edits sync across linked copies while preserving placements and off-grid SFX), and add colored song **Sections** shown along the ruler. Click **Mixer** beside **Snap** above the timeline to open the 5-bus **Audio mixer** (volume, pan, mute/solo, HPF, 3-band EQ, compressor, reverb, Voice → Music sidechain ducking, loudness target, and synchronized WAV **Export stems**).
- **Templates** — Open **Templates** from the layer inspector or Motion sheet to jump straight to **Workshop → Graphics** (18 built-in templates plus saved selections).

## Several timelines

A project can hold more than one timeline: the full film and a teaser, or two storyboards to compare. Click the name of the timeline beside the project's name to add, copy, rename, open or delete one. Each has its own storyboard, clips and sound. All of them share the project's media, so a copy takes no extra room. Crimson opens the one you worked on last.

For agents and the command line, a timeline has an id of its own, like `launch~2`, that works wherever a project's id does.

## Media

Open **Media** to import footage, photos and sound without adding them to the timeline. The plus puts a file on the timeline, the layers put it on top.

Import audio files together or add them one by one from **Media** to place them in sequence. Moving the playhead or changing the selection starts a new sequence. A new voice looks for space between other voice lines and on-camera dialogue. As recordings finish, Crimson adjusts the lines it placed to fit their actual lengths. Drag or nudge a line to choose its position yourself. Music and effects can still play under speech.

### Notes, chords and loops

Open **Music** and click the instrument name, initially **Jazz Grand**. Choose a family or search for a sound. The play icon auditions a row without changing your part. Click the name to select it, or close the browser to keep your current instrument. The **Bloodsynth** group contains the original sounds.

In **Note**, press a piano key to hear a single pitch or choose a chord such as **Minor 7**. **Octave** sets the register from 1 to 6. **Drums** recalls the last kit, initially **Studio tight**, and **Keys** returns to your last pitched instrument. Select a kit from **Drum kits** and use the arrows beside **Pads** to reach the remaining percussion. The ten 41-pad kits share a pattern. The 12-pad analog and original eight-pad kits each keep a separate draft.

To make a two-second loop that plays four times, try this sequence.

1. Choose **Loop** and find **Pluck** in **Bloodsynth**. Set **16 steps**, **1/16** and **120 BPM**. Choose **Clear all** to start with rests.
2. Select step 1, set octave 2 and play C. Select step 2 and choose **Hold** to extend it. Try G on step 7 and B♭ (the A♯ key) on step 11. **Rest** removes a note and its held tail.
3. Set **Plays** to 4 and choose **Preview**. Adjust **Force** and **Variation**. Choose **Add at playhead** to place the eight-second clip.
4. Open **Music** again at the same time. Switch to **Drums** and try the starter beat. Click a step and tap pads to add or remove hits. Add the beat to hear both parts together.
5. Select a clip and choose **Edit music**. **Update music** replaces it in place. **Cancel** leaves the clip alone. Use **Undo** to restore an earlier take.

The tempo ranges from 60 to 240 BPM. Each step lasts a quarter, eighth or sixteenth note. A single note can also last a half or whole note. **Plays** counts the first pass and allows up to eight plays within 60 seconds. For long clips, **Preview** plays complete cycles up to 16 seconds. The timeline plays the entire clip.

In a small window, scroll the panel for more controls and use **Timeline** to return to the tracks. **Music → Describe with ChatGPT** still opens the online music prompt. [Use these tools from a terminal or MCP](command-line.md#offline-instruments-and-loops).

### MIDI keyboards and drum pads

1. Plug in your controller and open **Music → MIDI**. Choose the input bearing its name. If it was connected after opening the list, choose **Refresh**. A USB controller sends notes to Crimson, which plays the sound through your computer.
2. Play a few notes. The matching keys and pads light up blue, and the number beside the last note shows its velocity. **Play only** lets you rehearse without changing the score. Switch to **Step input** to enter notes or hits at the selected step. Up to four pitches can share a step. The sustain pedal holds pitched notes.
3. For an Akai MPK mini or a similar controller, try **Drums**. Notes 36–43 play the first eight pads and 44–51 reach more percussion on larger kits. Choose **General MIDI** for conventional drum assignments. When a pitched instrument is selected, channel 10 and learned pads play the last kit alongside the keys.
4. If the pads trigger the wrong drums, open **MIDI → Learn pads**, choose a drum and tap its physical pad. Repeat as needed, then choose **Done**. The mapping remembers both note and channel and is saved for this input on this computer. **Reset pads** restores the default bank. Use the controller’s note mode if its pads are sending CC or program changes.
5. Choose **Loop**, select the instrument or kit you want to record, set the tempo, step count and division, then choose **Clear all** for a blank pattern or keep the existing part. Press **Record**. Count four clicks, then play one pass. Crimson rounds each onset to the nearest step, keeps individual velocities and adds held steps for longer notes. Drum hits layer onto the existing pattern. A new pitched onset replaces the pitches on that step.
6. **Stop** ends a pass early. **Undo pass** restores the previous pattern. **Preview** plays the result without the click. Choose **Add at playhead** or **Update music** to save it. To record keys and drums on separate tracks, add each part at the same playhead position.

Only the visible part is recorded. Crimson prepares the selected instrument in the background, including while MIDI setup is open. A first strike can be quiet while a sound loads. Recording still captures its timing and velocity. Preview and saved clips use the full instrument at the recorded pitches.

If the audio output drops out, follow the on-screen count-in and step indicator. MIDI input keeps working. After the pass, check your speakers or headphones, then choose **MIDI → Retry audio**. You can keep the controller connected. To release stuck notes and stop the current pass, choose **MIDI → All notes off**. Leaving Music closes the input so other apps can use it.

### Sound effects

1. Move the playhead to the action and open **Effect**. Choose **All effects** to search 225 sounds. Use the play button to audition one, then click its name to select it. This leaves the timeline as it was.
2. Adjust **Pitch**, **Force** or **Variation** and press **Preview**. The same settings reproduce the same sound.
3. Press **Add at playhead**. With **Pinned to shot** on, the sound follows the shot when you trim earlier clips. Turn it off for a fixed time.
4. Select the effect and choose **Edit sound** to try another take. **Update sound** replaces it in place. **Undo** restores the earlier take.

Blood Sound adds 177 effects, from footsteps and weather to animal calls, vehicles and keyboard switches. The **Bloodsynth** family keeps the original 48 sounds. When the timeline leaves little space, scroll for the controls.

| For | Choose | Sounds |
| --- | --- | --- |
| Transitions | Cuts and Builds | Whoosh, whip pan, tape stop, glitch cut, riser, reverse hit, bass drop, cinematic boom |
| Interface feedback | UI and Alerts | Bubble pop, toggle, select, dismiss, message, confirm, error, power up |
| Foley | Foley | Footstep, page turn, camera shutter, zipper |
| Eight seconds of ambience | Nature | Rain, wind gusts, campfire, ocean surf |
| Percussion | Drums and Cymbals | Kick, snare, handclap, low tom, closed and open hi-hats, ride, crash |

The offline controls shape a built-in sound. To describe a different sound in words, choose **Effect → Describe with ChatGPT**. This uses an online provider. Change the prompt or write **Feedback for the next take** and choose **Rerun effect**. Music also accepts a **Genre** and has its own **Rerun music** button.

### Imported files

Crimson copies what you import into the project, in the background. You can use a clip right away: until its copy is complete, Crimson uses the original. The originals are never moved or deleted. Footage in a project from an earlier version stays where it is until you choose **Copy into project**.

If a file has gone somewhere else, **Find** shows Crimson where. It then looks for other missing files in the same folder.

## Saving

Crimson saves by itself, about half a second after every change. Saving writes one small file and leaves your footage alone, however much there is of it.

About every ten minutes Crimson keeps an older save, up to 20 for each timeline. They are listed below the timelines. **Go back to it** brings one back, and Undo takes that back. If a project file is ever damaged, Crimson opens the newest older save and keeps the damaged file, too. Older saves hold your edits, not your footage, so keep a backup of your files.

## Cut the words

Open **Words** and Crimson writes down what is said in your footage and voiceovers. Transcription runs on your computer for free. On macOS 26 or later, Crimson asks Apple Speech first. Windows, Linux and Macs without an available Apple language model use local Whisper. It downloads the speech model once. Your footage stays on your computer.

Select words as in any text and press Delete: they are gone from the video. Select words and choose **Edit words** to type corrected or new wording; the text, quotes and captions made by Words change while the video stays the same length. For a voiceover, the edited line becomes its new script, and **Rerun audio** makes a fresh voice take from it. **Listen again** forgets hand-edited wording and the saved transcription, then listens to the audio again. **Remove ums** and **Shorten pauses** clean up a whole interview. **Add captions** puts the words on the picture, each one lit as it is said. The music goes on under your cuts.

Cuts and wording edits update captions made in Words and the times of the highlights. If you rewrote a cue with a different word count in Motion, Crimson keeps your text and prompts you to review it. **Make the captions again** replaces the Words captions and keeps separately imported subtitles. Export a fresh SRT after a cut. The previous file stays on disk.

An agent can do the same: "Cut this interview down to the part about the ferry timetable."

## Takes

Film, AI pictures and worlds come out different every time. **3 more takes** makes three and says what they cost. The numbers above the clip's settings switch between all takes you have, and going back to one costs nothing.

To try a lot quickly, set **Takes per clip** in Ideas to 2, 3 or 4. From then on Crimson makes that many of every AI film and picture in this video at once, and every price it shows counts them all. Worlds are made once, because each one renders for a long time, and so is whatever an export still has to make. For agents and the command line it is `--takes 3`, or just say so.

For a hand-over to DaVinci Resolve, note that the [timeline file](exports.md#captions-and-resolve) holds the row of clips and the sound. What lies on top is only in a finished export.
