"""Material interfaces, physical grain and lens-path lighting in local Cycles."""
import copy
from statistics import fmean, pstdev
import unittest

if __package__:
    from .baku_frames import CpuFrames, baku, crop, difference
else:
    from baku_frames import CpuFrames, baku, crop, difference


def optical_cell():
    # No background texture or light. A neutral reference behind two
    # thicknesses makes absorption directly measurable, even at low spp.
    return {
        "version": 1,
        "camera": {**baku.CAMERA, "ortho": 4},
        "objects": [
            {**baku.BOX, "id": "lens", "material": "medium", "position": [-1, 0, 1], "size": [1.4, .1, 1.5]},
            {**baku.BOX, "id": "foot", "material": "medium", "position": [1, 0, 1], "size": [1.4, .5, 1.5]},
            {**baku.BOX, "id": "flat", "material": "white", "position": [0, 1, 1], "size": [6, .01, 3]},
        ],
        "materials": [
            {"id": "medium", "color": "#ffffff", "transmission": 1, "roughness": 0, "ior": 1.01,
             "absorption": {"color": "#ffb469", "distance": .5}},
            {"id": "white", "type": "unlit", "color": "#ffffff", "strength": .85},
        ],
        "environment": {"color": "#000000", "strength": 0},
        "finish": {"view": "Standard", "shutter": 0},
    }


@unittest.skipUnless(baku.CHECKERS, "needs JXA or Node")
class OfflineOptics(unittest.TestCase):
    preflight = baku.OfflineBaku.preflight

    def test_interior_must_close_and_cannot_hide_in_a_surface_layer(self):
        scene = optical_cell()
        def check(message=None):
            self.preflight([{"id": "test", "scene": scene}], message)
        check()
        lathe = {"id": "lens", "type": "lathe", "material": "medium", "profile": [[0, 0], [1, 0], [.8, 1], [0, 1]]}
        scene["objects"][0] = lathe
        check()
        lathe["profile"].pop()
        check("closed object")
        mesh = {"id": "lens", "type": "mesh", "material": "medium",
                "vertices": [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]],
                "faces": [[0, 1, 2], [1, 0, 3], [3, 0, 2], [2, 1, 3]]}
        scene["objects"][0] = mesh
        check()
        mesh["faces"][1].reverse()
        check("closed object")
        mesh["faces"][1].reverse()
        scene["materials"].append({"id": "film", "layers": [{"type": "noise", "material": "medium"}]})
        check("base material")

    def test_numeric_bounds_and_ray_flags_are_not_generic_properties(self):
        scene = optical_cell()
        for fields, reason in [
            ({"grain": {"size": 0, "height": .000001}}, "size"),
            ({"grain": {"size": 1, "axis": [0, 0, 0], "roughness": .25}}, "direction"),
            ({"grain": {"size": 1}}, "variation"),
            ({"absorption": {"color": "#aa8855", "distance": -1}}, "distance"),
            ({"thinFilm": {"nm": 120000}}, "nm"),
            ({"thinFilm": {"nm": 140, "program": "abc"}}, "program"),
        ]:
            data = copy.deepcopy(scene)
            data["materials"][0].update(fields)
            self.preflight([{"id": "test", "scene": data}], reason)
        for rays in [{}, {"camera": "false"}, {"external": True}]:
            scene["objects"][2]["rays"] = rays
            self.preflight([{"id": "test", "scene": scene}], "rays")


class LocalOptics(CpuFrames):
    def test_beer_lambert_uses_distance_and_shows_card_only_in_transmission(self):
        scene = optical_cell()
        scene["objects"][2]["rays"] = {"camera": False, "shadow": False, "diffuse": False, "glossy": False}
        frame = self.render("medium", scene, draft=False, quality="final")
        left, center, right = (crop(frame, x, 61, 24, 22) for x in (51, 116, 180))
        self.assertLess(fmean(center), 4)
        thin = [fmean(left[i::3]) for i in range(3)]
        thick = [fmean(right[i::3]) for i in range(3)]
        self.assertGreater(thick[0], 214)
        self.assertLess(abs(thin[0] - thick[0]), 4)
        self.assertGreater(thin[1] - thick[1], 31)
        self.assertGreater(thin[2] - thick[2], 69)
        self.assertGreater(thick[1], thick[2] + 42)

    def test_physical_grain_moves_with_the_part_and_keeps_real_scale(self):
        scene = optical_cell()
        scene["objects"] = [{**baku.BOX, "size": [1.3, .3, 1.3], "material": "grain",
                             "position": [-.5, 0, 1], "keys": [{"t": 1, "position": [.5, 0, 1], "scale": [2, 1, 1]}]}]
        scene["materials"] = [{"id": "grain", "type": "surface", "color": "#949494", "strength": 1,
                               "grain": {"size": .13, "aspect": 4, "axis": [0, 0, 1], "contrast": .9}}]
        a = self.render("grain-start", scene)
        b = self.render("grain-end", frame=9)
        left, right = crop(a, 68, 45, 56, 54), crop(b, 132, 45, 56, 54)
        self.assertGreater(pstdev(left), 8)
        self.assertLess(difference(left, right), 6)
        self.assertGreater(difference(left, crop(b, 137, 45, 56, 54)), 10)

    def test_thin_film_changes_with_thickness_and_view_angle(self):
        # A neutral, uniform illumination separates interference from a
        # coloured environment or light gradient reflected on the surface.
        scene = optical_cell()
        scene["environment"] = {"color": "#ffffff", "strength": .88}
        scene["camera"]["ortho"] = 2.45
        scene["objects"] = [{"type": "sphere", "material": "foil", "size": [2, 2, 2],
                             "id": "glaze", "smooth": True, "segments": 96, "position": [0, 0, 1]}]
        film = {"id": "foil", "color": "#161519", "roughness": .091, "ior": 1.515}
        scene["materials"] = [film]

        def sample(nm):
            if nm:
                film["thinFilm"] = {"nm": nm, "ior": 1.98}
            frame = self.render(f"film-{nm}", scene, draft=False, quality="final")
            def red_green(x):
                block = crop(frame, x, 62, 14, 12)
                return fmean(block[::3]) - fmean(block[1::3])
            return red_green(117), red_green(28)

        base, border = sample(0)
        self.assertLess(max(abs(base), abs(border)), 5)
        face, edge = sample(535)
        self.assertGreater(face, 20)
        self.assertLess(edge, -12)
        cool, warm = sample(620)
        self.assertLess(cool, -14)
        self.assertGreater(warm, 6)

    def test_optics_survive_reopen_and_use_the_correct_channels(self):
        scene = optical_cell()
        scene["materials"][0].update({
            "thinFilm": {"nm": 448, "ior": 1.36}, "coat": .74, "coatIor": 1.41, "coatTint": "#ffeedd",
            "grain": {"size": .013, "aspect": 51, "rings": True, "roughness": .06, "height": .0001},
            "sheen": .12, "sheenRoughness": .19, "sheenTint": "#99815a", "anisotropy": .5,
            "subsurface": .05, "subsurfaceScale": .008, "subsurfaceRadius": [1, .54, .31],
        })
        scene["lights"] = [{"id": "snoot", "type": "area", "position": [-2, -2, 3], "power": 6,
                            "rays": {"glossy": False, "diffuse": False, "volume": False}}]
        self.build(scene)
        path = str(self.dir / "cell.blend")
        self.ba("session.save", "--path", path)
        self.ba("session.open", "--path", path)
        result = self.probe("""
            const tree=bpy.data.materials.get('medium').node_tree;
            const artist=tree.nodes.find(n=>n.type==='BSDF_PRINCIPLED' && n.outputs[0].is_linked);
            const key=s.objects.get('snoot');
            [artist.inputs.get('Thin Film Thickness').default_value,
             artist.inputs.get('Subsurface Scale').default_value,
             artist.inputs.get('Sheen Roughness').default_value,artist.inputs.get('Coat IOR').default_value,
             artist.inputs.get('Tangent').is_linked,artist.inputs.get('Normal').is_linked,
             tree.nodes.get('Material Output').inputs.get('Volume').is_linked,
             key.visible_glossy,key.visible_diffuse,key.visible_volume_scatter,key.visible_transmission]
        """)
        for actual, expected in zip(result[:4], [448, .008, .19, 1.41]):
            self.assertAlmostEqual(actual, expected, places=5)
        self.assertEqual(result[4:], [True, True, True, False, False, False, True])


if __name__ == "__main__":
    unittest.main()
