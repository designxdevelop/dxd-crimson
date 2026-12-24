# Motion and graphics

A shot's `motion` object frames its source. A project's `layers` array draws over the cut from back to front. A title can start halfway through a clip, stay on screen across a cut, and disappear before the next one. The preview and the export use the same Core Image compositor.

## Example

This project fragment moves a label up into frame, tracks a pointer across the first two seconds, and changes the label's position for a portrait export. The timing here assumes a video at least three seconds long.

```json
{
  "layers": [
    {
      "id": "label", "type": "callout", "text": "Choose a color",
      "x": 30, "width": 32, "height": 12, "fontSize": 4,
      "start_ms": 250, "duration_ms": 2500,
      "keyframes": [
        {"property": "y", "time": 0, "value": 90, "easing": "easeOut"},
        {"property": "y", "time": 350, "value": 78},
        {"property": "opacity", "time": 0, "value": 0},
        {"property": "opacity", "time": 200, "value": 100}
      ],
      "overrides": {"9:16": {"x": 50, "width": 80}}
    },
    {
      "id": "pointer", "type": "cursor", "start_ms": 0, "duration_ms": 2000,
      "anchorX": 0, "anchorY": 0, "y": 45,
      "keyframes": [
        {"property": "x", "time": 0, "value": 15, "easing": "easeInOut"},
        {"property": "x", "time": 850, "value": 60},
        {"property": "pulse", "time": 850, "value": 0, "easing": "easeOut"},
        {"property": "pulse", "time": 1300, "value": 100}
      ]
    }
  ]
}
```

To zoom in on the top left of a web clip, place this `motion` object on its shot. Both the anchor in the source and its position on the canvas are 20% from the left and 25% down. That point stays fixed through the push.

```json
{
  "motion": {
    "fit": "fill", "x": 20, "y": 25, "anchorX": 20, "anchorY": 25,
    "keyframes": [
      {"property": "scale", "time": 0, "value": 100, "easing": "bezier", "curve": [0.2, 0.8, 0.2, 1]},
      {"property": "scale", "time": 600, "value": 160}
    ]
  }
}
```

## Coordinates and time

- Measure `x`, `y`, `width` and `height` in percent of the canvas. Coordinates start at the upper left. A group supplies its children with their own canvas.
- Set `x` and `y` to place the layer's anchor on the canvas. The anchor's location within the layer is `anchorX`, `anchorY`. All four values default to 50. Scale and opacity default to 100 percent. Rotation is clockwise in degrees.
- Use `start_ms` and `duration_ms` for each layer. The first millisecond is included and the end is excluded. Zero or omitted duration runs until the parent ends. `hidden: true` hides the layer and its children.
- Keyframe times are milliseconds from the start of the layer or shot. Each numeric property animates independently. Before the first key and after the last key, the nearest key holds. The key at the start of each segment sets its easing. Choose `linear` (default), `hold`, `easeIn`, `easeOut`, `easeInOut`, `spring`, `bounce` or `bezier`. Bézier handles use `curve: [x1, y1, x2, y2]`.
- Add `"beat": {"property": "scale", "amount": 8, "bpm": 120, "offset": 100}` for a pulse every 500 ms beginning 100 ms in. Each pulse adds 8 points to the current scale and decays exponentially. Set the tempo and offset to match the music.
- Add `"loop": "cycle"` to start the keyframes again after the last one, or `"pingpong"` to run them back and forth. An object such as `{"rotation": "cycle"}` loops single properties.
- Add `"wiggle": {"property": "rotation", "amount": 4, "perSecond": 2, "seed": 1}` for smooth random movement on top of the value, or a list of up to 16. The same `seed` always gives the same movement. `offset` shifts it in milliseconds.

`overrides` maps aspect ratios to a partial replacement for a shot's motion or a layer. An overridden property takes precedence over its base keyframes. When an override supplies a `keyframes` array, it replaces the whole base array. Groups select overrides by the final output aspect.

## Framing

Use `cropLeft`, `cropRight`, `cropTop` and `cropBottom` to remove percentages of the original image before sizing. `fit` can be `fill` to cover the canvas, `fit` to show the whole picture or `stretch` to match both sides independently. Shots default to fill and image layers default to fit. `background` sets the shot's exposed canvas color and defaults to black. Alpha export leaves the exposed canvas clear.

For a photo with no headline or subheadline, editing motion loads the original image so you can recover edges cropped from the generated clip. To go back to that clip, clear the shot's motion object.

## Playback speed

Set `speed` on a shot's motion object to a percentage from 0 to 1600. Use 0 to freeze the picture and 100 for normal speed. An optional `endSpeed` creates a linear speed ramp. For example, `{"speed":50,"endSpeed":150}` starts at half speed and ends at one and a half times normal speed, covering the same source duration overall.

Set `reverse` to true to play the selected motion backwards. These controls apply to the whole shot across aspect ratios. Retiming keeps the cut length, holds the last available picture if the source runs out, and mutes the clip's own audio. Separate music and voice tracks keep their timing. When you split or trim an animated shot in the editor, the two pieces keep their place in the original animation.

## Layers

| Type | Properties and behavior |
| --- | --- |
| `text`, `caption`, `callout` | `text`, `font`, `weight` (100–900), `fontSize` (% canvas height), `align` (left, center, right), `tracking` (% em), `color`, `background`, `padding`, `radius`, `hug`. With `hug` the background is only as large as the words. Text wraps and shrinks to fit the box. Animate `reveal` from 0 to 100 for a typewriter effect. |
| `shape` | `shape` can be `rect`, `ellipse`, `line`, `arrow`, `star` or `path`. `color` sets the fill. `stroke` and `strokeWidth` set the outline. `radius` rounds a rectangle's corners. |
| `image` | `path` is a local image file in the project's assets. A logo keeps its aspect inside the layer's box by default. SVG artwork is rasterized for the target size. |
| `video` | `path` is a local video file in the project's assets or renders. `trim_in_ms` is where it starts inside the file, `source_ms` how long the file is, `volume` its sound in percent (default 100). It fits, crops, masks, moves and animates like an image, and fills its box by default. |
| `cursor` | Put `anchorX` and `anchorY` at zero to position the tip. Animate `pulse` from 0 to 100 for a ring in the `highlight` color. |
| `group` | Place a nested `layers` array inside the group. Child times are relative to the group start. The group clips its contents to its own bounds. |
| `null` | Never drawn. It moves the layers that name it as their `parent`. |
| `camera` | Reframe everything below the camera as one image. Put labels above the camera to keep them stationary. |
| `adjustment` | Apply effects to the stack below. Opacity controls the mix with the original picture. |
| `mask` | Apply a mask to the combined picture beneath this layer. |

Use hex colors such as `#ff2e4c` and `#151518e6`. The optional last pair sets alpha. Padding, radius and stroke width are percentages of the shorter side of the layer.

**Word timing.** Set `highlight` to a color and provide `wordTimes` as an array of start times in milliseconds relative to the layer. Each whitespace-separated word takes the highlight in turn. Alternatively, animate `activeWord` with hold keys. The first word has index 0 and −1 clears the highlight.

**Path drawing.** Give a path `points` such as `[[0, 20], [35, 90], [100, 5]]`, in percent of the layer box. A path is open by default. Set `closed` to true for filled polygons. Animate `trim` from 0 to 100 with a positive stroke width to draw a line, arrow, hollow ellipse or hollow path. Filled shapes reveal from left to right.

## Text animation

`animator` brings a text, caption or callout in or out by its parts. Lines, spacing and kerning stay as they are without it.

```json
{"type": "text", "text": "Made for autumn", "duration_ms": 4000,
 "animator": {
   "by": "word", "clip": true,
   "in": {"y": 115, "duration": 800, "stagger": 70, "easing": "bezier", "curve": [0.16, 1, 0.3, 1]},
   "out": {"opacity": 0, "duration": 300, "stagger": 20}
 }}
```

| Field | Meaning |
| --- | --- |
| `by` | `character` (default), `word` or `line` |
| `clip` | Cut each part off at the edge of its line, so that it rises out of nothing |
| `in`, `out` | Where the parts come from and where they go. `out` needs a `duration_ms` on the layer. |

`in` and `out` have the same fields. Leave out what should not change.

| Field | Meaning |
| --- | --- |
| `x`, `y`, `blur` | Distance and blur in percent of the type size |
| `scale`, `rotation`, `opacity` | Percent, degrees and percent. Opacity fades evenly, whatever the easing. |
| `duration`, `stagger` | Milliseconds one part takes (500), and until the next part starts (40) |
| `easing`, `curve` | As for a keyframe. In defaults to `easeOut`, out to `easeIn`. |
| `order` | `forward`, `backward`, `center` or `random` |
| `scatter` | `true` sends each part another way, up to `x`, `y` and `rotation` |
| `seed` | Another number gives another random order and direction |

If a layer is too short for both ends, they play faster.

## Parents, mattes and motion blur

**Parent.** Set `parent` to the `id` of another layer in the same list. The layer then moves, turns and scales with it. The parent's opacity, anchor and size do not matter, and it works while hidden or outside its own time. A parent that rests at (50, 50) changes nothing, so its children keep the coordinates of the canvas. A layer cannot be its own ancestor: such a circle counts as no parent.

**Matte.** Set `"matte": {"layer": "title", "mode": "alpha"}` to show a layer only where another layer of the same list is. `alphaInverted` shows it everywhere else. `luma` and `lumaInverted` use the brightness of the other layer. The other layer is no longer drawn itself. To put a picture inside letters, give the picture a text layer as its matte.

Parent and matte are the same in every layout.

**Motion blur.** Set `"motionBlur": true` on a layer, a camera or a shot's motion. `shutter` is the angle in degrees, 180 by default and up to 720. Only movement made in Motion is blurred, not the movement inside a video.

## Masks and effects

Choose `mask` of `rect` or `ellipse`. Set `maskX`, `maskY`, `maskWidth`, `maskHeight` as percentages of the local box, with the center at (50, 50) and full size at (100, 100). The shot's local box is its cropped source. A mask on an adjustment uses the entire canvas. Set `maskRadius` to round a rectangular mask, `maskFeather` to soften edges and `maskInvert` to keep the outside.

| Control | Units |
| --- | --- |
| `exposure` | Stops, default 0 |
| `contrast`, `saturation` | Percent, default 100 |
| `brightness` | −100 to 100, default 0 |
| `blur`, `maskFeather` | Thousandths of canvas height for blur, or local height for feather |
| `vignette`, `glow`, `grain` | 0 to 100, default 0 |

A graphic layer's `blend` can be `normal`, `screen`, `multiply`, `overlay`, `difference` or `add`. Footage stays in the render context's working color space, including values above SDR white. Graphic colors are authored in sRGB.
