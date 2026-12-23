# Website motion

In Motion, select a Website clip that uses Scroll or Hold. Choose **Frame a section** to hold on a CSS selector such as `#pricing`, or **Timed scroll stops** to place stops at the playhead. Apply the edit and make the clip again to record the new path. The preview uses the last recorded take until then. Fly and Wall use their own scene layouts.

This example holds the top for 400 ms, scrolls to the pricing section over one second, pauses there for 600 ms, then moves to the bottom over 800 ms. Repeating a target at two times creates a pause without a jump.

```json
{
  "motion": {
    "web": {
      "stops": [
        {"time": 0, "position": 0, "easing": "hold"},
        {"time": 400, "position": 0, "easing": "easeInOut"},
        {"time": 1400, "selector": "#pricing", "easing": "hold"},
        {"time": 2000, "selector": "#pricing", "easing": "easeOut"},
        {"time": 2800, "position": 100}
      ]
    }
  }
}
```

- Use up to 64 stops, each with a distinct `time` in whole milliseconds from 0 to 86400000. The recorder sorts them in time order and holds the first and last position outside the path. Splitting a clip preserves its original clock.
- Each stop takes either a `position` from 0 to 100 percent of the available vertical scroll, or a `selector` up to 512 characters long. The first matching element in the document must have a visible layout box in the main scrolling area.
- For a selector, `align` matches the top (0), center (50, default) or bottom (100) of the element to the same point in the viewport. A positive `offset` scrolls farther down in CSS pixels. A negative one leaves space above the target. The recorder clamps the result to page bounds. Stops inherit these settings from `web` unless specified individually.
- Set `easing` on the outgoing stop to `linear`, `easeIn`, `easeOut`, `easeInOut` (default) or `hold`. Hold stays at the current position until the next stop, then cuts to it.

For a single section, set `"web": {"selector": "main .features", "align": 0, "offset": -64}` inside the shot's `motion`. A nonempty `stops` list takes priority. Remove `web` to restore the clip's default camera.

Crimson measures the page once for each capture size. Content that loads later can shift. Fixed overlays and consent prompts may cover the shot. Directed capture uses scrolling only and leaves those controls alone. Use selectors for content already present on the page. Elements inside iframes and shadow roots are outside the selector search.
