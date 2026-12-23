# Editing in Motion

Select a clip and open **Motion** in the Mac app, or **Motion & layers** in Web Studio. The preview is silent and SDR. It uses the same compositor as export but may skip preview frames while you drag. For an unmade clip, you can still design graphics over the placeholder.

**Apply** saves the session. **Cancel** lets you discard it. On the Mac, one Undo in the main editor reverses an applied session.

## Frame a screen recording

1. Select the clip in the bottom timeline row. Choose **Inset screen** to fit it inside a rounded frame. Set **Canvas background** to a brand color.
2. Move to a point in time and choose **Camera → Focus on a point…**. Click the part of the recording to magnify. Drag the ends of the camera bar to set how long the move lasts.
3. Add **Pointer → Move and click** for an editable pointer. In **Animate**, choose **Position X** or **Position Y** and drag the dots on the canvas. A pointer captured in the [original recording](recording.md) stays in the footage.
4. Add **Effects → Blur a region** or **Spotlight**. Move or resize the mask with the handles. For a mask attached to a clip or graphic, open **Mask** and enable **Edit mask on canvas**.
5. Drag the time ruler to review the cut. Press **H** for a clear view and **G** to check the safe guides. A camera or effect changes only the layers below it. Place labels above it to keep them still.

For a website clip filmed by Crimson, use [Website motion](website-motion.md) to set a selector or scroll path. Make the clip again after applying those changes.

## Size and arrange

- Choose **Fit** to show the whole image, **Fill** to cover the frame, or **Stretch** to match both dimensions. Crop values remove a percentage from the source before fitting.
- Drag inside the outline to move. Corners scale around the anchor. Side handles change a graphic's width or height. The handle above the box rotates it. Drag the crosshair to move the anchor without moving the artwork.
- Switch **Transform** from **%** to **px** to edit position, size and type in canvas pixels. A group's children use its local dimensions. The project stores percentages so the layout scales with export resolution.
- Choose **Only 9:16** or another layout to adjust just that aspect ratio. The preview uses the project's short edge. Return to **Default layout** to change shared values. Layer existence, timing, source speed and website capture are shared across layouts.
- Click a layer name to select it. Use the inspector arrows to move it up or down. **Layer → Group with layer below** combines two neighbors. New items added with a group selected go inside it if their start time falls in its range.

## Animate a property

1. Click the diamond above a numeric field to set the first keyframe.
2. Move the playhead, then drag on the canvas or change the field. Crimson adds another keyframe to the animated property.
3. In **Animate**, choose a property to see its individual keys. Drag a diamond on the timeline to change its time. The easing setting belongs to the segment leaving that key. For **Custom Bézier**, drag the two handles or type their coordinates.
4. Choose **Pulse to a beat** to add a repeating change. Set the tempo and first beat to match the music. A tempo written in the music prompt provides the initial value.

Presets replace the tracks they animate. Undo restores the original keys. A shot's **Playback speed** controls keep its length fixed. Different start and end speeds make a ramp. Retiming or reversing silences the clip's own audio.

## Import artwork and captions

- **Image** copies a local asset into the project. Web Studio rasterizes to PNG with a maximum long edge of 4096 pixels. The Mac app keeps the original file.
- **Text → Import SRT or VTT…** places a group on the project clock. Only cues inside the cut are included. Expand the group and double-click text on the canvas to edit it. Inline WebVTT timestamps can drive word highlighting.
- **More → Import Lottie JSON…** converts simple Bodymovin shapes, solids, text and transform keys to editable layers. Curved paths are sampled. Animated artwork can use its first shape or color. Parenting, precompositions, expressions, media assets and 3D effects are unsupported. Check the converted artwork against the source.

Press **?** for shortcuts. The [motion data reference](motion.md) describes the saved properties and timing.
