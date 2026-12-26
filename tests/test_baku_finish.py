"""Scene-authored finishing, tested with data preflight and actual Cycles pixels."""
from statistics import fmean, pstdev
import unittest

if __package__:
    from .baku_frames import CpuFrames, baku, crop, difference
else:
    from baku_frames import CpuFrames, baku, crop, difference

GRADE = {"type": "grade", "slope": [1.4, 1, .5], "offset": [.07, 0, -.06], "power": [.9, 1, 1.2]}
INK = {"type": "ink", "color": "#001023", "range": [.07, .27]}
PALETTE = {"type": "palette", "stops": [[0, "#124072"], [.5, "#00d897"], [1, "#f26022"]],
           "interpolation": "step", "range": [0, .28]}
VIGNETTE = {"type": "vignette", "stops": -2, "center": [.25, .75], "range": [.1, .42]}
GRAIN = {"type": "grain", "amount": .6, "size": 1.7, "seed": 23}
POSTERIZE = {"type": "posterize", "levels": 4}


def plate(*passes, **options):
    finish = {"view": "Standard", **options}
    if passes:
        finish["passes"] = list(passes)
    return {"version": 1, "seed": 229, "camera": baku.CAMERA, "objects": [{**baku.BOX, "material": "square"}],
            "materials": [{"id": "square", "type": "unlit", "color": "#e8edef"}],
            "environment": {"color": "#787878"}, "finish": finish}


@unittest.skipUnless(baku.CHECKERS, "needs macOS or Node for preflight")
class FinishContract(unittest.TestCase):
    preflight = baku.OfflineBaku.preflight

    def test_stack_and_per_operation_settings(self):
        def validate(scene, error=None):
            self.preflight([{"id": "tones", "scene": scene}], error)
        validate(plate(GRADE, PALETTE, INK, {**GRAIN, "still": True}, VIGNETTE, {**POSTERIZE, "mix": .2},
                       {"type": "grade", "hue": 67, "saturation": 1.5}, distortion=-.1))
        validate(plate(*([GRADE] * 9)), "1…8")
        validate(plate(distortion=1), ".distortion")
        for invalid, detail in [
            (None, "needs grade"), ({"type": "constructor"}, "needs grade"), ({"type": "grade"}, "finishing control"),
            ({"type": "ink"}, "needs color"), ({"type": "grain"}, "needs amount"),
            ({**INK, "code": "ignored"}, "unsupported"), ({**INK, "mix": 1.1}, ".mix"),
            ({**INK, "range": [1, 1]}, "increasing"), ({**POSTERIZE, "levels": 11.5}, "integer"),
            ({**PALETTE, "stops": [[1, "#000000"], [.7, "#abcdef"]]}, "increasing"),
            ({**GRADE, "power": [1, 1]}, ".power"), ({**VIGNETTE, "center": [0, -1]}, ".center"),
            ({**GRAIN, "amount": 3}, ".amount"), ({**GRAIN, "size": 0}, ".size"),
        ]:
            with self.subTest(invalid=invalid):
                validate(plate(invalid), detail)


class FinishFrames(CpuFrames):
    def test_reproduction_and_continuity_of_sensor_grain(self):
        first = self.render("first", plate(GRAIN))
        last = self.render("last", frame=9)
        self.assertGreater(pstdev(crop(first, 10, 0, 220, 20)), 6)
        self.assertGreater(difference(first, last), 5)
        self.assertLess(difference(first, self.render("retry", frame=1)), 1)
        self.assertLess(difference(last, self.render("cut", plate(GRAIN), elapsed_ms=333)), 3)
        pinned = self.render("pinned", plate({**GRAIN, "still": True}))
        self.assertLess(difference(pinned, self.render("still", frame=8)), 1)

    def test_colour_and_luminance_operations_apply_in_order(self):
        clean = self.render("clean", plate())
        disabled = self.render("disabled", plate({**INK, "mix": 0}))
        self.assertLess(difference(clean, disabled), 1)
        grade = self.render("warm", plate(GRADE))
        chip = crop(grade, 10, 10, 16, 16)
        self.assertGreater(fmean(chip[::3]) - fmean(chip[2::3]), 60)
        colors = self.render("map", plate(PALETTE))
        self.assertLess(difference(crop(colors, 10, 10, 16, 16), bytes.fromhex("00d897") * 256), 4)
        self.assertLess(difference(crop(colors, 120, 64, 16, 16), bytes.fromhex("f26022") * 256), 4)
        inked = self.render("ink", plate(PALETTE, INK))
        mask = [i for i, (a, b) in enumerate(zip(colors, inked)) if a > b + 70]
        self.assertGreater(len(mask), 100)
        self.assertLess(len(mask), 5000)
        self.assertGreater(difference(inked, self.render("reverse", plate(INK, PALETTE))), .2)
        self.assertGreater(difference(inked, self.render("stepped", plate(PALETTE, INK, POSTERIZE))), 5)
        gray = self.render("gray", plate(PALETTE, {"type": "grade", "saturation": 0}))
        self.assertLess(difference(gray[::3], gray[1::3]), 2)

    def test_distortion_and_local_exposure(self):
        original = self.render("flat", plate())
        self.assertGreater(difference(original, self.render("lens", plate(distortion=.28))), .5)
        graded = self.render("local", plate(VIGNETTE))
        self.assertLess(difference(crop(graded, 60, 32, 8, 8), crop(original, 60, 32, 8, 8)), 2)
        self.assertLess(fmean(crop(graded, 60, 105, 8, 8)), fmean(crop(original, 60, 105, 8, 8)) * .65)

    def test_finish_does_not_tint_the_next_take(self):
        scene = plate()
        scene["objects"] = [{"id": "portal", "type": "opening", "position": [0, 0, 1], "width": 2, "height": 2}]
        scene["finish"] = {"view": "AgX"}
        before = self.render("bare", scene)
        scene["finish"]["passes"] = [PALETTE, GRADE]
        after = self.render("wash", scene)
        self.assertGreater(difference(crop(before, 0, 0, 48, 48), crop(after, 0, 0, 48, 48)), 10)
        self.assertLess(difference(crop(before, 112, 56, 32, 32), crop(after, 112, 56, 32, 32)), 2)


if __name__ == "__main__":
    unittest.main()
