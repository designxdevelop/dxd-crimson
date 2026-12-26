"""Real CPU-only Cycles lighting and offline checks. Run python3 tests/test_baku_panorama.py."""
import shutil
from statistics import fmean, pstdev
import unittest

if __package__:
    from .baku_frames import CpuFrames, baku, crop, difference
else:
    from baku_frames import CpuFrames, baku, crop, difference


@unittest.skipUnless(baku.CHECKERS, "needs macOS or Node for offline scene checks")
class PanoramaPreflight(unittest.TestCase):
    preflight = baku.OfflineBaku.preflight

    def check(self, panorama, error=None, *, catalog=None, **environment):
        scene = {"version": 1, "camera": baku.CAMERA, "objects": [],
                 "environment": {**environment, "panorama": panorama}}
        row = {"id": "at-dusk", "scene": scene}
        if catalog is not None:
            row["panoramas"] = catalog
        self.preflight([row], error)

    def test_catalog_allows_only_known_ids_without_accessing_images(self):
        self.check({"source": "studio_window"}, color="#143454", zenith="#e8b3e9", strength=.6)
        self.check({"source": "coastal_dusk", "visible": True, "turn": -90, "strength": 100})
        self.check({"source": "mill-1", "strength": 0}, catalog=["mill-1"])
        self.check({"source": "mill-1"}, "imported panorama", catalog=["mill"])
        self.check({"source": "mill-1"}, "imported panorama", catalog="mill-1")
        for source in ["../test", "/assets/map.hdr", "C:\\Local\\Sky", "https://example.org", "x" * 65, "", 5]:
            self.check({"source": source}, "panorama ID", catalog=[source])

    def test_rejects_conflicting_backgrounds_and_unusable_settings(self):
        p = {"source": "studio_window"}
        self.check({}, "needs source")
        self.check(p, "inherited sky", sky={"sun": 7})
        for name, value in [("strength", 0), ("color", "#000000"), ("zenith", "#eeeeee")]:
            self.check({**p, "visible": True}, "visible to false", **{name: value})
        for name, value in [("strength", -1), ("strength", 101), ("turn", 3601), ("turn", "90"),
                            ("visible", 1), ("path", "forbidden.hdr"), ("panorama_path", "other.hdr")]:
            self.check({**p, name: value}, "panorama." + name)


# One chrome reflector, a diffuse grey sphere and solid glass on the same
# matte floor. No lamps. All light must come from the world.
def stage(source, turn=90, strength=1, visible=False):
    panorama = {"source": source, "turn": turn, "strength": strength, "visible": visible}
    background = {} if visible else {"color": "#143454"}
    materials = [{"id": "mirror", "color": "#ffffff", "metallic": 1, "roughness": .018},
                 {"id": "matte", "color": "#c4c4c4", "roughness": .65},
                 {"id": "clear", "color": "#ffffff", "roughness": 0, "transmission": 1, "ior": 1.42}]
    spheres = [{"id": f"test{i}", "type": "sphere", "material": m["id"], "position": [(i - 1) * 1.6, 0, .66],
                "size": [1.32, 1.32, 1.32], "segments": 64} for i, m in enumerate(materials)]
    floor = {"id": "table", "type": "box", "material": "matte", "size": [20, 6, .1], "position": [0, 0, -.05]}
    return {"version": 1, "objects": spheres + [floor], "materials": materials,
            "camera": {"position": [0, -6.4, 1.65], "target": [0, 0, .69], "lens": 43},
            "finish": {"view": "Standard"}, "environment": {"panorama": panorama, **background}}


class PanoramaFrames(CpuFrames):
    def test_loft_turn_exposure_contact_shadow_and_reflections(self):
        right = self.render("right", stage("studio_window", 90))
        left = self.render("left", stage("studio_window", -90))
        dim = self.render("dim", stage("studio_window", 90, .25))
        for rgb in [right, left, dim]:
            self.assertLess(difference(crop(rgb, 24, 10, 20, 10), bytes.fromhex("143454") * 200), 3)
        # Read opposite cheeks of the matte sphere and its contact shadow.
        def side(rgb, x):
            return fmean(crop(rgb, x, 60, 13, 14))
        self.assertGreater(side(right, 139), side(right, 104) + 40)
        self.assertGreater(side(left, 104), side(left, 139) + 20)
        self.assertGreater(side(right, 139), side(dim, 139) + 40)
        self.assertGreater(fmean(crop(right, 94, 120, 18, 12)), fmean(crop(right, 121, 102, 14, 10)) + 35)
        for x in [32, 182]:  # chrome, glass
            reflection = crop(right, x, 54, 40, 37)
            self.assertGreater(pstdev(reflection), 28)
            self.assertGreater(difference(reflection, crop(left, x, 54, 40, 37)), 22)

    def test_camera_visibility_and_custom_map_survive_a_cold_reopen(self):
        plan = stage("coastal_dusk", 0)
        del plan["finish"]  # default AgX
        plan["environment"] = {"panorama": {"source": "coastal_dusk"}}
        hidden = self.render("hidden", plan)
        plan["environment"]["panorama"]["visible"] = True
        shown = self.render("shown", plan)
        self.assertGreater(difference(crop(shown, 10, 0, 220, 35), crop(hidden, 10, 0, 220, 35)), 60)
        for x in [32, 107, 182]:
            self.assertLess(difference(crop(hidden, x, 54, 40, 37), crop(shown, x, 54, 40, 37)), 4)
        # The sunset is 60 degrees right of the centre of this file. A
        # project map aligned at -60 should match the built-in's 0 exactly.
        local = self.dir / "Blue hour.hdr"
        shutil.copyfile(baku.BRIDGE / "surfaces/coastal_dusk.hdr", local)
        plan["environment"]["panorama"].update(source="dusk", turn=-60)
        shot = self.render("custom", plan, panoramas=["dusk"], panorama_path=str(local))
        self.assertLess(difference(shot, shown), 2)
        save = str(self.dir / "light.blend")
        self.ba("session.save", "--path", save)
        local.unlink()
        self.ba("session.reset", "--width", "256", "--height", "144", "--fps", "24", "--samples", "3")
        self.ba("session.open", "--path", save)
        self.assertEqual(self.probe("""
            const t=Array.from(s.world.node_tree.nodes).find(n=>n.type==='TEX_ENVIRONMENT');
            return [t.projection,!!t.image.packed_file,t.image.is_float,t.image.colorspace_settings.name];
        """), ["EQUIRECTANGULAR", True, True, "Linear Rec.709"])
        self.assertLess(difference(shot, self.render("last", frame=9)), 2)

    def test_moving_camera_matches_the_next_shot_in_world_space(self):
        plan = stage("studio_window", 0, .7, True)
        del plan["finish"]
        end = [1.55, -6.4, 1.65]
        plan["camera"].update(position=[-1.55, -6.4, 1.65], keys=[{"t": 1, "position": end}])
        first = self.render("start", plan)
        last = self.render("end", frame=9)
        # As the camera moves right around the subject the window crosses
        # the frame, and its reflections move over the chrome and glass.
        self.assertGreater(fmean(crop(first, 49, 4, 28, 20)), fmean(crop(last, 49, 4, 28, 20)) + 60)
        self.assertGreater(fmean(crop(last, 185, 4, 26, 20)), fmean(crop(first, 185, 4, 26, 20)) + 100)
        for x in [32, 182]:
            self.assertGreater(difference(crop(first, x, 54, 42, 37), crop(last, x, 54, 42, 37)), 18)
        plan["camera"]["position"] = end
        del plan["camera"]["keys"]
        cut = self.render("cut", plan, elapsed_ms=375)
        self.assertLess(difference(last, cut), 2)

    def test_unlit_pigment_and_background_survive_zero_ambient_light(self):
        plan = stage("studio_window", 0, 0)
        plan["environment"].update(zenith="#f000ff", strength=.45)
        plan["materials"][0] = {"id": "mirror", "type": "unlit", "color": "#fa2ed7"}
        result = self.render("unlit", plan)
        self.assertLess(difference(crop(result, 42, 63, 16, 16), bytes.fromhex("fa2ed7") * 256), 4)
        self.assertGreater(fmean(crop(result, 18, 4, 5, 4)[::3]), fmean(crop(result, 18, 35, 5, 4)[::3]) + 16)
        self.assertLess(fmean(crop(result, 137, 63, 12, 12)), 9)

    def test_missing_or_invalid_custom_path_cannot_substitute_another_image(self):
        for path in ["", "relative.hdr", "https://example.org/a.hdr", str(self.dir / "other.png")]:
            message = self.build(stage("dome"), error=True, panoramas=["dome"], panorama_path=path)
            self.assertIn("verified local HDR", message)
        missing = self.dir / "lost.hdr"
        message = self.build(stage("dome"), error=True, panoramas=["dome"], panorama_path=str(missing))
        self.assertIn("could not open the HDR image", message)
        self.assertNotIn(str(self.dir), message)


if __name__ == "__main__":
    unittest.main()
