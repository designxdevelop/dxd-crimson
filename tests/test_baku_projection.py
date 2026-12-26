"""Metric texture projection, orientation, and tangent directions in real CPU frames."""
import json
import math
import re
import subprocess
import unittest

if __package__:
    from .baku_frames import CpuFrames, baku, crop, difference
else:
    from baku_frames import CpuFrames, baku, crop, difference


PANEL = {"id": "left", "type": "box", "size": [1, .12, 1.5], "position": [-1, 0, 1], "material": "paper"}
COPY = {"id": "right", "type": "instance", "source": "left", "position": [1, 0, 1], "scale": [1.75, 2, .8]}
FRONT = {"version": 1, "camera": {**baku.CAMERA, "ortho": 4}, "finish": {"view": "Standard", "shutter": 0}}
PRINT = {"id": "paper", "type": "unlit"}


def pigment(x, y):
    # Asymmetric mark, so a reflection can't pass for a rotation.
    if 14 < x < 77 and 15 < y < 36 or 23 < x < 40 and 23 < y < 79:
        return (229, 247, 176)
    if 52 < x < 83 and 53 < y < 82:
        return (244, 134, 30)
    return (170, 34, 7) if x < y else (42, 69, 153)


def centre(image, x=64, y=72):
    return crop(image, x - 24, y - 24, 48, 48)


def counterclockwise(patch):
    pixels = [patch[i:i+3] for i in range(0, len(patch), 3)]
    return b"".join(pixels[y * 48 + x] for x in reversed(range(48)) for y in range(48))


@unittest.skipUnless(baku.CHECKERS, "needs macOS or Node for offline checks")
class ProjectionPreflight(unittest.TestCase):
    preflight = baku.OfflineBaku.preflight

    @unittest.skipUnless(baku.NODE, "reads the map of scans as an ES module")
    def test_material_menu_matches_the_packaged_scans(self):
        # Check the native/web picker and the JS renderer use identical IDs,
        # including in an installation with no user library or network.
        source = (baku.ROOT / "src/surface_assets.blood").read_text(encoding="utf-8")
        ids = re.findall(r'StockSurface \{ id: "([^"]+)"', source)
        command = "import {scans} from './scene_spec.js'; console.log(JSON.stringify(Array.from(scans)))"
        scans = dict(json.loads(subprocess.check_output(
            [baku.NODE, "--input-type=module", "-e", command], text=True, cwd=baku.BRIDGE)))
        self.assertEqual(ids, list(scans))
        guide = (baku.BRIDGE / "SCENE.md").read_text(encoding="utf-8")
        for key, scan in scans.items():
            self.assertIn(key, guide)
            sample = baku.ROOT / "assets/surfaces" / (key.replace(":", "-") + ".png")
            self.assertTrue(sample.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"), sample)
            for channel in ["diff", "nor_gl", "disp", "arm"]:
                path = baku.BRIDGE / "surfaces" / f"{scan['name']}_{channel}_{scan.get('resolution', '1k')}.jpg"
                self.assertGreater(path.stat().st_size, 1024)
                with path.open("rb") as image:
                    self.assertEqual(image.read(2), b"\xff\xd8", str(path))
        materials = [{"id": f"m{i}", "texture": {"source": key}} for i, key in enumerate(ids)]
        self.preflight([{"id": "library", "scene": {**FRONT, "objects": [], "materials": materials}}])
        for wrong in ["scan:unknown", "scan:../../wood", "scan:__proto__", "scan:https://example.com"]:
            materials[0]["texture"]["source"] = wrong
            self.preflight([{"id": "library", "scene": {**FRONT, "objects": [], "materials": materials}}],
                           "Paths and URLs")

    def test_layered_finishes_validate_the_graph_and_all_uv_consumers(self):
        salt = {"id": "salt", "texture": {"source": "scan:plaster"}}
        top = {"type": "light", "direction": [0, 0, 1], "material": "salt"}
        dust = {"type": "noise", "color": "#405060"}
        def check(layers, error=None, source=salt, objects=None, **fields):
            plan = {**FRONT, "objects": [PANEL] if objects is None else objects,
                    "materials": [{"id": "paper", "layers": layers}, source], **fields}
            self.preflight([{"id": "finish", "scene": plan}], error)
        check([dust, top, {"type": "cavity", "material": "salt"}])
        check([top, dust], "before mixing")
        check([top] * 3, "two material mixes")
        check([top], "24 per scene", materials=[salt] + [
            {"id": "m" + str(i), "layers": [top]} for i in range(25)])
        for value in ("paper", "missing"):
            check([{**top, "material": value}], "another surface")
        check([top], "another surface", {"id": "salt", "type": "volume", "density": .04})
        check([top], "already mixes", {**salt, "layers": [{"type": "noise", "material": "paper"}]})
        check([top], "true displacement", {**salt, "texture": {**salt["texture"], "displace": .03}})
        check([top], "true displacement", {**salt, "layers": [{"type": "wave", "displace": 0}]})
        check([{**top, "roughness": .2}], "roughness")
        check([{**top, "blend": "screen"}], "colour to blend")
        uv = {**salt, "texture": {**salt["texture"], "projection": "uv"}}
        check([top], "mesh.uv", uv)
        check([top], "terrain and water", uv, objects=[], environment={"sea": {"material": "paper"}})
        mesh = {"id": "print", "type": "mesh", "vertices": [[0, 0, 0], [1, 0, 0], [0, 0, 1]],
                "faces": [[0, 1, 2]], "uv": [[0, 0], [1, 0], [0, 1]], "material": "paper"}
        check([top], source=uv, objects=[mesh])

    def test_tile_distance_and_orientation_are_checked_before_render(self):
        def check(error=None, **texture):
            material = {**PRINT, "texture": {"source": "artwork", **texture}}
            plan = {**FRONT, "objects": [PANEL], "materials": [material]}
            self.preflight([{"id": "tiles", "scene": plan, "image_path": True}], error)

        check(tile=.001, turn=3600)
        check(tile=10000, turn=-3600, stretch=[1, 2, 3], offset=[-.25, 0, .5])
        check(projection="triplanar", scale=.5, turn=-45)
        for value in [0, -1, .0009, 10001, "2", [1, 2], None, True]:
            check(".tile", tile=value)
        for value in [-3601, 3601, "90", {}, None, False]:
            check(".turn", turn=value)
        check("Omit scale", tile=1, scale=1)
        check("requires triplanar", projection="uv", tile=1)
        check("Paths and URLs", source="../grain", tile=.4)
        check(".shader", shader="untrusted", turn=90)
        check(".path", path="/tmp/grain.png", tile=.4)
        check(".matchColor", source="scan:soil", matchColor="yes")
        check("calibrated", matchColor=True)
        check("material tint", source="scan:shore", matchColor=True)


class ProjectionFrames(CpuFrames):
    def test_only_coincident_layers_share_the_same_texture_reads(self):
        tex = {"source": "scan:shore", "tile": .8, "turn": 32}
        damp = {"id": "damp", "texture": {**tex, "relief": .35}, "roughness": .1}
        mask = {"type": "gradient", "axis": "X", "space": "world", "range": [-.1, .1], "material": "damp"}
        base = {"id": "paper", "texture": tex, "layers": [mask]}
        plan = {**FRONT, "objects": [PANEL, COPY], "materials": [base, damp],
                "environment": {"panorama": {"source": "studio_window", "strength": .45}}}
        def maps():
            return self.probe("""
              const tree = bpy.data.objects.get("left").active_material.node_tree;
              return tree.nodes.filter(n => n.type === "TEX_IMAGE").length;
            """)
        both = self.render("same", plan)
        self.assertEqual(maps(), 12)  # 4 channels × 3 projections, with different normal strengths
        damp["texture"]["turn"] = -43
        moved = self.render("turned", plan)
        self.assertEqual(maps(), 24)
        self.assertLess(difference(centre(moved), centre(both)), 1)
        self.assertGreater(difference(centre(moved, 192), centre(both, 192)), 1)

    def test_a_mask_switches_whole_finishes_including_normals_and_reflections(self):
        wood = {"id": "paper", "texture": {"source": "scan:walnut", "tile": 2}}
        metal = {"id": "iron", "texture": {"source": "scan:steel", "tile": 2}}
        scene = {**FRONT, "objects": [PANEL, COPY], "materials": [wood, metal],
                 "environment": {"panorama": {"source": "studio_window", "strength": .4}}}
        original = self.render("wood", scene)
        mask = {"type": "gradient", "axis": "X", "space": "world", "range": [-.1, .1], "material": "iron"}
        wood["layers"] = [mask]
        mixed = self.render("mixed", scene)
        # A linked copy uses the same finish, but sits across the mask.
        self.assertLess(difference(centre(mixed), centre(original)), 1)
        self.assertGreater(difference(centre(mixed, 192), centre(original, 192)), 4)
        self.assertEqual(self.probe("""
          const tree = bpy.data.objects.get("left").active_material.node_tree;
          const mix = tree.nodes.find(n => n.type === "MIX_SHADER");
          return [1, 2].map(i => mix.inputs[i].links[0].from_node.inputs.get("Normal").is_linked);
        """), [True, True])
        self.assertEqual(self.probe("return bpy.data.images.filter(i => i.packed_file && i.source === 'FILE' && !i.name.endsWith('.hdr')).length;"), 8)
        scene["materials"] = [{**metal, "id": "paper"}]
        control = self.render("iron", scene)
        self.assertLess(difference(centre(mixed, 192), centre(control, 192)), 2)

    def test_animated_masks_can_expose_another_material_without_altering_geometry(self):
        mask = {"type": "gradient", "range": [.65, .75], "axis": "X", "space": "world", "flow": [6, 0, 0],
                "material": "ink"}
        ink = {"id": "ink", "type": "unlit", "color": "#0000ff",
               "keys": [{"t": 1, "color": "#00ff00"}]}
        base = {**PRINT, "color": "#ff0000", "layers": [mask]}
        scene = {**FRONT, "objects": [PANEL, COPY], "materials": [base, ink]}
        start = self.render("print", scene)
        end = self.render("reveal", frame=9)
        def strongest(image, x):
            rgb = centre(image, x)
            return max(range(3), key=lambda i: sum(rgb[i::3]))
        self.assertEqual([strongest(image, x) for image in (start, end) for x in (64, 192)], [0, 2, 1, 1])

    def test_wood_defaults_to_the_captured_grain_size_and_keeps_all_maps_in_one_pack(self):
        material = {"id": "paper", "texture": {"source": "scan:walnut"}}
        scene = {**FRONT, "objects": [PANEL, COPY], "materials": [material],
                 "environment": {"color": "#ffffff", "strength": 1.6}}
        wood = self.render("wood", scene)
        self.assertEqual(self.probe("return bpy.data.images.filter(i => i.packed_file).length;"), 4)
        material["texture"]["tile"] = 1.8
        self.assertLess(difference(wood, self.render("metric", scene)), 1)
        material["texture"]["turn"] = 90
        across = self.render("across", scene)
        self.assertGreater(difference(centre(wood), centre(across)), 2)
        material["texture"] = {"source": "scan:steel"}
        metal = self.render("plate", scene)
        self.assertGreater(difference(centre(wood), centre(metal)), 5)
        material.update(metallic=0)
        self.assertGreater(difference(centre(metal), centre(self.render("paint", scene))), 3)

    def test_photographed_grain_can_match_the_pigment_instead_of_multiplying_it(self):
        from statistics import fmean, pstdev
        layer = {"source": "dark_rock", "tile": 0.65}
        material = {**PRINT, "color": "#3c6190", "texture": layer}
        scene = {**FRONT, "objects": [PANEL], "materials": [material]}
        bare = centre(self.render("multiply", scene))
        layer["matchColor"] = True
        matched = centre(self.render("match", scene))
        self.assertGreater(difference(bare, matched), 35)
        for i, expected in enumerate((60, 97, 144)):
            self.assertAlmostEqual(fmean(matched[i::3]), expected, delta=15)
        self.assertGreater(pstdev(matched[2::3]), 3)
        layer["amount"] = 0
        plain = centre(self.render("flat", scene))
        self.assertLess(pstdev(plain[2::3]), 2)
        layer.update(amount=1, matchColor=False)
        self.assertLess(difference(bare, centre(self.render("off", scene))), 1)

    def test_metres_on_linked_scaled_panels_and_an_animated_turn(self):
        print_file = baku.texture_png(self.dir / "ink.png", pigment)
        turn = {"t": 1, "position": [1, 0, 1.125], "rotation": [0, 90, 0]}

        def show(name, **texture):
            material = {**PRINT, "texture": {"source": "artwork", **texture}}
            scene = {**FRONT, "objects": [PANEL, {**COPY, "keys": [turn]}], "materials": [material]}
            return self.render(name, scene, image_path=print_file)

        # The orthographic gate covers four metres in 256 pixels.
        # A 0.5 m tile must repeat every 32 pixels in both directions.
        first = show("tile", tile=.5)
        self.assertLess(difference(centre(first), centre(first, 192)), 5)
        for dx, dy in [(32, 0), (0, 32)]:
            self.assertLess(difference(crop(first, 35, 32, 22, 52), crop(first, 35 + dx, 32 + dy, 22, 52)), 5)

        last = self.render("translation-rotation", frame=9)
        # In the final pose the print moved up eight pixels and rotated
        # clockwise. Undo just those two operations when comparing samples.
        self.assertLess(difference(centre(first, 192), counterclockwise(centre(last, 192, 64))), 5)
        self.assertLess(difference(centre(first), centre(last)), 2)
        quarter = show("grain", tile=.5, turn=90)
        self.assertLess(difference(centre(quarter), counterclockwise(centre(first))), 5)
        self.assertGreater(difference(centre(quarter), centre(first)), 30)
        legacy = show("relative", scale=2)
        self.assertGreater(difference(centre(legacy), centre(legacy, 192)), 25)

    def test_sheared_parent_keeps_the_same_physical_scale_on_distinct_meshes(self):
        # A 45 degree child under nonuniform parent scale has non-orthogonal
        # local axes. Cancel only the visible direction of its X tangent.
        rig = {"id": "rig", "type": "group", "position": [1, 0, 1], "scale": [1.4, .45, .8]}
        other = {"id": "right", "type": "box", "material": "other", "size": [1.5, .14, 1.65],
                 "rotation": [0, 45, 0], "parent": "rig"}
        angle = math.degrees(math.atan(.8 / 1.4))
        materials = [{**PRINT, "id": name, "texture": {"source": "artwork", "tile": 1.2, "turn": t}}
                     for name, t in (("paper", 0), ("other", angle))]
        art = baku.texture_png(self.dir / "ink.png", pigment)
        scene = {**FRONT, "objects": [PANEL, rig, other], "materials": materials}
        rgb = self.render("shear", scene, image_path=art)
        self.assertLess(difference(centre(rgb), centre(rgb, 192)), 4)

    def test_all_six_projection_faces_keep_the_same_handedness(self):
        # Present ±Y, ±X and ±Z with each face's positive V pointing up.
        poses = [[0, 0, 0], [0, 0, 180], [0, 0, -90], [0, 0, 90], [90, 0, 0], [-90, 180, 0]]
        objects = [{**PANEL, "id": f"face{i}", "size": [.84, .84, .84], "rotation": angles,
                    "position": [-1.25 + 1.25 * (i % 3), 0, 1.5 - i // 3]} for i, angles in enumerate(poses)]
        material = {**PRINT, "texture": {"source": "artwork", "tile": .5, "turn": 17}}
        art = baku.texture_png(self.dir / "ink.png", pigment)
        faces = self.render("axes", {**FRONT, "objects": objects, "materials": [material]}, image_path=art)
        for y in (40, 104):
            for x in (48, 128, 208):
                self.assertLess(difference(centre(faces, 48, 40), centre(faces, x, y)), 5)

    def test_normal_maps_rotate_with_the_grain_and_respect_mirrored_uvs(self):
        # A coloured normal pattern leans towards the sun on just the
        # asymmetric mark. This verifies both sign and shading orientation.
        normal = baku.texture_png(self.dir / "tilt.png", lambda x, y:
                                  (206, 128, 228) if pigment(x, y)[1] > 100 else (49, 128, 228))
        panels = [PANEL, {**COPY, "rotation": [0, 0, 180], "scale": [1.75, .7, .8]}]
        quad = {"id": "left", "type": "mesh", "position": [-1, 0, 1], "faces": [[0, 1, 2, 3]],
                "vertices": [[-.5, 0, -.5], [.5, 0, -.5], [.5, 0, .5], [-.5, 0, .5]],
                "uv": [[0, 0], [1, 0], [1, 1], [0, 1]], "material": "paper"}
        mirror = {**quad, "id": "right", "position": [1, 0, 1], "uv": [[1, 0], [0, 0], [0, 1], [1, 1]]}

        def lit(name, turn, uv=False):
            tex = {"projection": "uv", "scale": 2} if uv else {"tile": .5}
            material = {"id": "paper", "roughness": .86, "color": "#dadada",
                        "texture": {"source": "mark", "turn": turn, **tex}}
            lamp = {"id": "key", "type": "sun", "position": [0, -.55, 5] if turn else [4, -.55, 1],
                    "target": [0, 0, 1], "power": 3, "size": 1}
            scene = {**FRONT, "objects": [quad, mirror] if uv else panels, "materials": [material], "lights": [lamp]}
            return self.render(name, scene, surfaces={"mark": {"normal": normal}})

        side, up = lit("side", 0), lit("up", 90)
        self.assertLess(difference(centre(side), centre(side, 192)), 5)
        self.assertLess(difference(centre(up), centre(up, 192)), 5)
        self.assertGreater(difference(centre(side), centre(up)), 20)
        self.assertLess(difference(counterclockwise(centre(side)), centre(up)), 5)
        uv, turned = lit("uv", 0, True), lit("uv-turned", 90, True)
        self.assertGreater(difference(centre(uv), centre(uv, 192)), 75)
        self.assertLess(difference(centre(side), centre(uv)), 4)
        self.assertLess(difference(centre(up), centre(turned)), 4)

    def test_all_maps_share_the_same_three_projection_planes(self):
        texture = {"source": "dark_rock", "tile": 1.4, "turn": 32, "displace": .01, "height": .004}
        material = {"id": "paper", "texture": texture, "roughness": .53}
        scene = {**FRONT, "objects": [{**PANEL, "subdivide": 3}, COPY], "materials": [material],
                 "environment": {"color": "#ffffff", "strength": 2}}
        self.render("stone", scene)
        result = self.probe("""
            const nodes = s.objects.get("left").active_material.node_tree.nodes;
            const planes = new Map();
            for (const n of nodes) if (n.type === "TEX_IMAGE") {
              const key = n.inputs.get("Vector").links[0].from_node.name;
              if (!planes.has(key)) planes.set(key, new Set());
              planes.get(key).add(n.image.name);
            }
            return [Array.from(planes.values(), ids => ids.size), bpy.data.images.filter(i => i.packed_file).length];
        """)
        self.assertEqual(result, [[4, 4, 4], 4])  # colour, packed ARM, height and normal


if __name__ == "__main__":
    unittest.main()
