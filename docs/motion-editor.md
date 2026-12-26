# Editing in Motion

Select a clip and open **Motion** in the desktop app, or **Motion & layers** in Web Studio. The preview is silent and SDR. It uses the same compositor as export but may skip preview frames while you drag. For an unmade clip, you can still design graphics over the placeholder.

**Apply** saves the session. **Cancel** lets you discard it. One Undo in the desktop editor reverses an applied session. On Windows and Linux use Ctrl for ⌘ and Alt for Option.

## Frame a screen recording

1. Select the clip in the bottom timeline row. Choose **Inset screen** to fit it inside a rounded frame. Set **Canvas background** to a brand color.
2. Move to a point in time and choose **Camera → Focus on a point…**. Click the part of the recording to magnify. Drag the ends of the camera bar to set how long the move lasts.
3. Add **Pointer → Move and click** for an editable pointer. Press **P** to show its position and drag the dots on the canvas. A pointer captured in the [original recording](recording.md) stays in the footage.
4. Add **Effects → Blur a region** or **Spotlight**. Move or resize the mask with the handles. For a mask attached to a clip or graphic, open **Mask** and enable **Edit mask on canvas**.
5. Drag the time ruler to review the cut. Press **H** for a clear view and **G** to check the safe guides. A camera or effect changes only the layers below it. Place labels above it to keep them still.

For a website clip filmed by Crimson, use [Website motion](website-motion.md) to set a selector or scroll path. Make the clip again after applying those changes.

## Size and arrange

- Choose **Fit** to show the whole image, **Fill** to cover the frame, or **Stretch** to match both dimensions. Crop values remove a percentage from the source before fitting.
- Drag inside the outline to move. Corners scale around the anchor. Side handles change a graphic's width or height. The handle above the box rotates it. Drag the crosshair to move the anchor without moving the artwork.
- Switch **Transform** from **%** to **px** to edit position, size and type in canvas pixels. A group's children use its local dimensions. The project stores percentages so the layout scales with export resolution.
- Choose **Only 9:16** or another layout to adjust just that aspect ratio. The preview uses the project's short edge. Return to **Default layout** to change shared values. Layer existence, timing, source speed and website capture are shared across layouts.
- With more than eight layers, the list shows the ones over the clip you are on. **All 94**, or however many there are, shows the rest.
- Click a layer to select it. Shift-click selects all up to there, Command-click one more. A box dragged over empty lanes does the same. Selected layers move, trim, copy and delete together, on the canvas too. The inspector changes the first one.
- Use the inspector arrows or ⌘[ and ⌘] to change the order. ⌘G groups the selected layers, or one layer with its neighbor below. New items added with a group selected go inside it if their start time falls in its range.
- **[** and **]** move the start or the end of a layer to the playhead. With Option they trim it there. ⇧⌘D splits it. Trimming the start leaves the animation where it is in time.
- Press **⌘←** or **⌘→** to move selected layers in time by one frame, or ten with Shift. Use Ctrl on Windows and Linux. Plain arrows move layers on the canvas.

## Animate a property

1. Open a layer with the arrow beside its name, or press **P**, **S**, **R** or **T** for position, scale, rotation or opacity. **U** shows everything that is animated. Hold Shift to show one more. Click the stopwatch to set the first keyframe, or the diamond above a field in the inspector.
2. Move the playhead, then drag on the canvas or change the field. Crimson adds another keyframe to the animated property.
3. Drag keys on the timeline to change their time. Select several with Shift or with a box, across properties and layers. Hold Option and drag the first or last one to stretch them all. ⌘C and ⌘V copy keys to the playhead, also to another layer. **J** and **K** jump from key to key.
4. Right-click a key to choose an easing, or press **F9** for easy ease. The easing belongs to the way from this key to the next. The shape of a key tells its easing: a diamond is linear, a waisted one eases, a square holds.
5. Press ⇧F3 or the curve button for the graph. Drag keys to change time and value, and the round handles of a selected key to bend the curve. Both handles of a smooth key turn together. Hold Option to part them. **Speed** shows how fast a value changes.
6. In **Animate**, set **After the last key** to repeat a movement, or switch on **Wiggle** for random movement.
7. Choose **Pulse to a beat** to add a repeating change. Set the tempo and first beat to match the music. A tempo written in the music prompt provides the initial value.

## Animate text

Select a text and open **Animate**. Point at a name such as **Rise**, **Cascade** or **Typewriter** to see what it does, and click to use it. **In** is how the text arrives, **Out** how it leaves. Below you set whether letters, words or lines move, their order and their pace. **Comes from** has the distances. Text without its own duration gets one when it has a way out.

## Link layers

- **Parent** makes a layer follow another one. It stays where it is when you choose the parent. **More → Null to move other layers** adds an invisible parent for several layers.
- **Matte** shows a layer only where another layer is, for example a picture inside letters.
- **Motion blur** smears fast movement like a camera. A wider shutter smears more.

## Presets and speed

Presets replace the tracks they animate. Undo restores the original keys. A shot's **Playback speed** controls keep its length fixed. Different start and end speeds make a ramp. Retiming or reversing silences the clip's own audio.

## Import artwork and captions

- **Image** copies a local asset into the project. Web Studio rasterizes to PNG with a maximum long edge of 4096 pixels. The desktop app keeps the original file.
- **Text → Import SRT or VTT…** accepts files up to 2 MiB with up to 10,000 cues inside the cut. Motion groups them in batches of 1,000 and keeps the original timing. Undo removes the whole import. Expand a group and double-click text on the canvas to edit it. Inline WebVTT timestamps can drive word highlighting.
- **More → Import Lottie JSON…** converts simple Bodymovin shapes, solids, text and transform keys to editable layers. Curved paths are sampled. Animated artwork can use its first shape or color. Parenting, precompositions, expressions, media assets and 3D effects are unsupported. Check the converted artwork against the source.

Press **?** for shortcuts. The [motion data reference](motion.md) describes the saved properties and timing.
