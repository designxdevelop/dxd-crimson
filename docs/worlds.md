# 3D worlds

For a set that survives a cut, use [Cinemify Storyboard](storyboard-direction.md). A [Baku](baku-scenes.md) set keeps its geometry, materials, lighting and the final pose of an animation across visits. Baku includes the headless runtime. [Older standalone scenes](blender-scenes.md) can still use their original installation. These editable scenes accept data only.

## Existing scripted worlds

Crimson builds a continuous 3D shot in Blender from your description. With **From the brief**, the planner chooses the setting, scale, framing and movement for the subject. Review the prompt in the storyboard and edit it before making the shot.

A regular cut lets the shot end on its own. For a continuous join, select the following clip and choose its transition.

- **Through.** A world ends at an opening, and the next clip is already running behind it. The camera flies in, and there is no cut to see.
- **Flow.** A film begins with the last picture of the clip before it, and goes on from there.

The original world workflow can use an agent or the Director under **Ideas** to write and preview a program. Model charges can apply to this step. With **Prefer Local 3D** enabled, missing world programs block automatic generation. Review a directed alternative or supply a trusted program yourself. Allow about ten seconds for each frame at 1920 × 1080 on an M2 Max, so a world of five seconds takes about 25 minutes. Drafts take one. You can stop a render, or quit: the next one goes on where it was.

In a 4K video, or one with 60 frames a second, worlds are made in Full HD with up to 30 frames a second and scaled up. If one has to be sharper, choose the full size on its clip. In 4K at 60 frames that takes eight times as long.

Worlds are rendered by [Baku](https://trybaku.com), a headless Blender that Crimson brings along. In the app, add a **3D** clip and describe the place.
