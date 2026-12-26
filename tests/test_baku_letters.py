"""Validate literal inscriptions and inspect an actual saved Baku scene on CPU."""
import unittest

if __package__:
    from .baku_frames import CpuFrames, baku, crop, difference
else:
    from baku_frames import CpuFrames, baku, crop, difference


def label(name, **fields):
    return {"id": name, "type": "letters", "height": .38, "depth": .03, "bevel": .002, **fields}


def sign(*objects):
    return {"version": 1, "camera": {**baku.CAMERA, "ortho": 4}, "objects": list(objects),
            "environment": {"color": "#000000"}, "finish": {"view": "Standard", "shutter": 0},
            "materials": [{"id": "copper", "type": "unlit", "color": "#ef4411"},
                          {"id": "blue", "type": "unlit", "color": "#1144ef"}]}


@unittest.skipUnless(baku.CHECKERS, "needs macOS or Node to validate scenes offline")
class LabelChecks(unittest.TestCase):
    preflight = baku.OfflineBaku.preflight

    def test_independent_unicode_and_required_legacy_headline(self):
        labels = [label("unit", text="12 °C"), label("word", text="ÉTÉ / 雪"), label("long", text="𐐀" * 160)]
        self.preflight([{"id": "numbers", "scene": sign(*labels)}])
        mixed = {"id": "mixed", "scene": sign(*labels, label("title"))}
        self.preflight([mixed], "headline")
        self.preflight([{**mixed, "headline": "A different title"}])
        self.preflight([{**mixed, "headline": "x" * 161}], "headline")

    def test_bad_explicit_labels_cannot_fall_back_to_a_headline(self):
        for value in [None, 4, True, ["a"], {}, "", "  \u3000", "\U00010400" * 161, "x" * 161,
                      "line\nbreak", "x\t", "n\x00ul", "x\x7f", "a\x85", "a\u2028b", "a\u2029b",
                      "a\u202eb", "\u200b", "x\ud800"]:
            with self.subTest(value=value):
                item = {"id": "index", "scene": sign(label("unit", text=value)), "headline": "Fallback"}
                self.preflight([item], "objects[0].text")
        self.preflight([{"id": "other", "scene": sign({**baku.BOX, "text": "Only labels"})}], "unsupported")


class LabelFrames(CpuFrames):
    def test_distinct_editable_words_and_materials_share_one_font_after_reopen(self):
        scene = sign(label("left", text="ON", position=[-1, 0, .81], material="copper"),
                     label("right", text="23", position=[1, 0, .81], material="blue"))
        self.build(scene, review=0, samples=4, font_path=str(baku.ROOT / "fonts/NunitoSans-Bold.ttf"))
        before = self.render("before")
        path = str(self.dir / "panel.blend")
        self.ba("session.save", "--path", path)
        self.ba("session.open", "--path", path)
        result = self.probe("""
            return ['left','right'].map(id => {
                const data = s.objects.get(id).data;
                return [data.name, data.body, data.materials[0].name, data.font.name, data.font.users];
            });
        """)
        self.assertNotEqual(result[0][0], result[1][0])
        self.assertEqual([row[1:3] for row in result], [["ON", "copper"], ["23", "blue"]])
        self.assertEqual(result[0][3:], result[1][3:])
        self.assertIn("Nunito", result[0][3])
        self.assertGreaterEqual(result[0][4], 2)
        after = self.render("after")
        self.assertLess(difference(before, after), 1)
        for x, primary, other in [(0, 0, 2), (128, 2, 0)]:
            side = crop(after, x, 0, 128, 144)
            self.assertGreater(sum(c > 128 for c in side[primary::3]), 100)
            self.assertLess(max(side[other::3]), 85)

    def test_mixed_labels_are_literal_and_independent_of_the_headline(self):
        literal = 'Été · ${dial} "07" \\ 12'
        scene = sign(label("plate", text=literal), label("title", position=[0, 0, 1]))
        self.build(scene, review=0, headline="Press")
        self.assertEqual(self.probe("return ['plate','title'].map(n => s.objects.get(n).data.body);"),
                         [literal, "Press"])
        self.assertIn("headline", self.build(scene, error=True, headline=""))
        self.assertIn("printable", self.build(sign(label("bad", text="x\n")), error=True, headline="Press"))


if __name__ == "__main__":
    unittest.main()
