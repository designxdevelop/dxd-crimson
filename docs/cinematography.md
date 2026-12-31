# Write a shot the camera can see

Start with **what changes**. Decide what the viewer should notice first and what they should understand a moment later. Pick a camera position and one visible clue that connects those moments.

> A diver spots something huge overhead.

Add direction to give the moment a shape.

> Hold on one eye through the mask. Focus on the iris, with the reflection on the glass slightly soft. Daylight ripples along the wet lower lid. A shadow cuts off the light. Only then does the diver look up.

The light disappears before the eye moves. The audience gets a fraction of a second to sense the creature before the diver does. Keeping the camera still makes that glance count.

## Try it in Crimson

1. Write the idea on the opening screen or under **Ideas → Storyboard**.
2. If you want to build more shots locally, turn on **Prefer local 3D**. It also works when you write the whole brief yourself.
3. Choose **Cinemify my prompt**. Read the suggested direction and the explanation below it. Change anything that feels wrong.
4. Choose **Add to brief** to append the edited direction. Only the direction goes into the brief. **Discard** keeps your original. On desktop, Undo removes an accepted addition in one step.
5. Choose **Create storyboard** or **New storyboard** when you are ready. Review the shots and estimated cost before **Make all**.

Cinemify sends the brief, style, canvas shape, duration settings and local rendering preference to your selected storyboard text model. One text request may incur a charge. It leaves your timeline alone, creates no footage and does not open links. Planning and making media are separate actions.

## A reusable prompt

> [Subject] does [one action]. Frame it from [where the camera is]. Keep [detail] sharp. Light from [source] hits [material]. When [something changes], [what the audience sees next]. Hold or cut on [specific moment].

Use only the parts you need. A lens number is optional. “The foreground ropes are soft and the knot on the sail stays sharp” tells the renderer what you want in focus.

## Three other directions

**A local product render**

> Frame a brushed steel kettle at handle height. Turn it just far enough for the window reflection to cross the curved body. Keep the room dark in the metal. As the reflection clears, a bead of water runs down the side.

The moving reflection describes the shape of the curve. The bead carries the story. Custom 3D objects use Baku or an imported mesh unless the brief literally matches one of Bloodshot’s studio templates.

**A wide exterior**

> A roof tile slides off an empty station as the train passes out of frame. Watch from the opposite platform in hard noon sun. Hold on the tile's shadow racing down the wall. Stay for the dust after it lands.

The passing train can stay outside the frame. Its effect on the station tells us how close it came.

**A bright, playful title**

> Shoot straight down at cream paper in open shade. Each letter is a thick cutout. Let the last one land crooked and spring back once. Keep the cut edges and their short shadows visible.

The small movement gives the title character without changing the camera.

## When a local render still looks artificial

Start with one frame. Check the silhouette, the direction of the shadows and what each surface reflects. Then check a short preview for weight and timing. Fix one thing per pass.

For a face in extreme close-up, the model needs eyelids that wrap around the eye, a curved wet cornea, individual lashes and skin texture. A prompt can describe these details. The scene still needs the geometry, materials and animation to produce them. For a custom shot, bring a prepared prop or import a rendered clip. Older standalone scenes still open with the original runtime.

For natural material detail, name the scale, shape and type of wear, where the moisture collects and how light grazes the edge. Select a Baku shot and open **Materials** to replace a surface while preserving the camera. Start with a [color image or normal map](baku-scenes.md#textures-and-real-relief), then add geometry where the contour needs to change. Test the same surface in a reverse angle. If an actor crosses the cut, check where their weight lands on the last and first frames.

**Prefer Local 3D** stops clip generation if a shot would need a provider and has no individual permission. Planning and Cinemify still use your writing model. [Direct the storyboard](storyboard-direction.md) to set the film’s visual language and prepare editable local scenes.
