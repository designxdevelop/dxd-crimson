"""Bounded local checks. No requests, model calls or post-hoc style inference."""
import json
from bisect import bisect_right
import os
import tempfile

import bpy
from mathutils import Vector


def luminance(path):
    # Read the saved PNG, so the check includes compositor and view-transform decisions.
    image = bpy.data.images.load(path, check_existing=False)
    try:
        # Review always writes an 8-bit display image. Measure its code values
        # directly so the view transform is never applied a second time.
        image.colorspace_settings.name = "Non-Color"
        pixels = image.pixels[:]
        values = sorted(0.2126 * r + 0.7152 * g + 0.0722 * b
                        for r, g, b in zip(pixels[0::4], pixels[1::4], pixels[2::4]))
    finally:
        bpy.data.images.remove(image)
    if not values:
        raise ValueError("The local review frame could not be read")
    result = {"black_fraction": round(bisect_right(values, 1.01 / 255) / len(values), 4)}
    for p in (5, 50, 95):
        v = values[(len(values) - 1) * p // 100]
        result[f"p{p}"] = round(v, 4)
    return result


def subject_members(scene, root):
    pending, result = [root], set()
    children = {}
    for ob in scene.objects:
        children.setdefault(ob.parent, []).append(ob)
    while pending:
        item = pending.pop()
        if item.type in ("MESH", "CURVE", "FONT"):
            result.add(item)
        pending.extend(children.get(item, ()))
    return result


def project(matrix, coords):
    for point in coords:
        x, y, z, w = matrix @ Vector((*point, 1))
        if w > 0 and -w <= z <= w:
            yield x / w * 0.5 + 0.5, y / w * 0.5 + 0.5


def framing(scene, members, notes):
    """Projected bounds indicate cropping. A small grid of rays separately checks visibility."""
    graph = bpy.context.evaluated_depsgraph_get()
    camera = scene.camera.evaluated_get(graph)
    r = scene.render
    matrix = camera.calc_matrix_camera(graph, x=r.resolution_x, y=r.resolution_y) @ camera.matrix_world.inverted_safe()
    points, budget, approximate = [], 200_000, False
    for ob in sorted(members, key=lambda obj: obj.name):
        visible = ob.evaluated_get(graph)
        mvp = matrix @ visible.matrix_world
        bounds = list(project(mvp, visible.bound_box))
        outside = any(x < 0 or x > 1 or y < 0 or y > 1 for x, y in bounds)
        # Curve bounds include control handles. Test the actual evaluated
        # silhouette before flagging a crop or moving a deliberately framed shot.
        if budget and (outside or visible.type != "MESH"):
            data = visible.data if visible.type == "MESH" else visible.to_mesh()
            try:
                if len(data.vertices) <= budget:
                    points.extend(project(mvp, (v.co for v in data.vertices)))
                    budget -= len(data.vertices)
                    continue
                approximate |= outside
            finally:
                if visible.type != "MESH":
                    visible.to_mesh_clear()
        elif outside:
            approximate = True
        points.extend(bounds)
    if not points:
        notes.append("Subject outside the camera depth range or without geometry")
        return {}
    xs, ys = zip(*points)
    bounds = min(xs), min(ys), max(xs), max(ys)
    left, bottom, right, top = bounds
    if approximate:
        notes.append("Complex subject near the frame edge. Check the full size preview")
    elif right < 0 or top < 0 or left > 1 or bottom > 1:
        notes.append("Subject outside the frame")
    elif left < 0 or bottom < 0 or top > 1 or right > 1:
        notes.append("Subject bounds cross the frame edge")
    inverse = matrix.inverted_safe()
    hits = 0
    if right >= 0 and top >= 0 and left <= 1 and bottom <= 1:
        for i in range(5):
            for j in range(5):
                x = max(0, left) + (min(1, right) - max(0, left)) * (i + 0.5) / 5
                y = max(0, bottom) + (min(1, top) - max(0, bottom)) * (j + 0.5) / 5
                near, mid = [inverse @ Vector((2 * x - 1, 2 * y - 1, d, 1)) for d in (-1, 0)]
                start = near.xyz / near.w
                direction = (mid.xyz / mid.w - start).normalized()
                for _ in range(3):
                    hit, loc, _, _, ob, _ = scene.ray_cast(graph, start, direction)
                    if not hit or ob.display_type != "WIRE":
                        hits += int(hit and ob in members)
                        break
                    start = loc + direction * 0.0001  # pass through the volume bounds
        if not hits:
            notes.append("No direct view of subject on the sample grid. Check occlusion or scale")
    return {"bounds": [round(x, 4) for x in bounds], "subject_hits": hits, "approximate": approximate}


def reframe(samples, aspect):
    """Smallest common shift bringing every sampled subject box inside the gate."""
    if not all("bounds" in sample and not sample["approximate"] for sample in samples):
        return None
    adjustment = []
    for axis in (0, 1):
        near = min(s["bounds"][axis] for s in samples)
        far = max(s["bounds"][axis + 2] for s in samples)
        if near >= 0 and far <= 1:
            adjustment.append(0)
        elif far - near < 0.94:
            shift = near - 0.03 if near < 0 else far - 0.97
            adjustment.append(shift if axis == 0 else shift / aspect)
        else:
            return None
    if any(adjustment) and max(abs(x) for x in adjustment) <= 0.35:
        return adjustment
    return None


def exposure_delta(samples):
    if all(0.005 < s["p95"] < 0.2 for s in samples):
        return 1.0
    if all(0.8 < s["p5"] < 0.995 for s in samples):
        return -1.0
    return 0.0


def verify(scene, first, samples, original):
    """Keep only corrections supported by the verification frames."""
    changes, reverted = first["changes"], []
    if "shift" in changes:
        for sample in samples:
            bounds = sample.get("bounds", [])
            if not sample.get("subject_hits") or sample.get("approximate") or not all(0 <= x <= 1 for x in bounds):
                scene.camera.data.shift_x, scene.camera.data.shift_y = original[:2]
                reverted.append("shift")
                break
    if "exposure" in changes:
        delta = changes["exposure"] - original[2]
        level = "p95" if delta > 0 else "p5"
        if any((after[level] - before[level]) * delta <= 0 for before, after in zip(first["frames"], samples)):
            scene.view_settings.exposure = original[2]
            reverted.append("exposure")
    return reverted


def evaluate(scene, cfg, objects, render_still):
    """At most three tiny stills per pass and at most one proposed adjustment."""
    r, cycles, camera = scene.render, scene.cycles, scene.camera.data
    review = cfg["scene"].get("review", {})
    members = subject_members(scene, objects[review["subject"]]) if "subject" in review else None
    initial = camera.shift_x, camera.shift_y, scene.view_settings.exposure
    original = (r.resolution_x, r.resolution_y, r.filepath, cycles.samples, cycles.adaptive_min_samples, scene.frame_current)
    scale = min(1, 288 / max(r.resolution_x, r.resolution_y))
    aspect = r.resolution_x / r.resolution_y
    r.resolution_x, r.resolution_y = max(2, round(r.resolution_x * scale)), max(2, round(r.resolution_y * scale))
    r.image_settings.file_format, r.image_settings.color_mode, r.image_settings.color_depth = "PNG", "RGB", "8"
    cycles.samples = min(cycles.samples, 4)
    cycles.adaptive_min_samples = min(cycles.samples, cycles.adaptive_min_samples)
    frames = sorted({scene.frame_start, (scene.frame_start + scene.frame_end) // 2, scene.frame_end})
    reports = []
    try:
        with tempfile.TemporaryDirectory(prefix="crimson-check-") as tmp:
            for index in range(cfg["review"]):
                samples, changes = [], {}
                for frame in frames:
                    scene.frame_set(frame)
                    path = os.path.join(tmp, f"check-{index}-{frame}.png")
                    render_still(scene, path)
                    notes = []
                    sample = {"frame": frame, "notes": notes, **luminance(path)}
                    if sample["p95"] - sample["p5"] < 0.02:
                        notes.append("Narrow luminance range")
                    if sample["black_fraction"] >= 0.4:
                        notes.append(f'{sample["black_fraction"]:.0%} near black. Check for crushed shadows if unintended')
                    if sample["p95"] < 0.2:
                        notes.append("Low highlights")
                    if sample["p5"] > 0.8:
                        notes.append("Few dark values")
                    if members is not None:
                        sample.update(framing(scene, members, notes))
                    samples.append(sample)
                if index + 1 < cfg["review"]:
                    if review.get("frame_subject"):
                        shift = reframe(samples, aspect)
                        if shift:
                            camera.shift_x += shift[0]
                            camera.shift_y += shift[1]
                            changes["shift"] = [round(camera.shift_x, 5), round(camera.shift_y, 5)]
                    if review.get("exposure"):
                        delta = exposure_delta(samples)
                        if delta:
                            scene.view_settings.exposure += delta
                            changes["exposure"] = scene.view_settings.exposure
                report = {"pass": index + 1, "frames": samples, "changes": changes}
                if index:
                    reverted = verify(scene, reports[0], samples, initial)
                    if reverted:
                        report["reverted"] = reverted
                reports.append(report)
                print("Crimson local check · " + json.dumps(report), flush=True)
                if not changes:
                    break
    finally:
        r.resolution_x, r.resolution_y, r.filepath, cycles.samples, cycles.adaptive_min_samples, frame = original
        scene.frame_set(frame)
    return reports
