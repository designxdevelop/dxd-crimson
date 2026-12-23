"""Run with python3 -m unittest -v tests/test_website_motion.py.

Only synthetic geometry and the bridge's pure math are used. Never launches a browser.
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bridges" / "web"))
import record as web  # noqa: E402


class WebsiteMotion(unittest.TestCase):
    def test_selector_alignment_and_boundaries(self):
        for align, expected in [(0, 900), (50, 600), (100, 300)]:
            stops = web.web_stops({"selector": "main #pricing", "align": align})
            points = web.scroll_points(stops, [800, 1200, [[900, 200]]])
            self.assertEqual([web.scroll_position(points, t) for t in (-1, 0, 998)], [expected] * 3)
        stops = web.web_stops({"offset": 25, "stops": [
            {"time": 800, "position": 100},
            {"time": 500, "selector": "header", "align": 0},
            {"time": 0, "selector": "#top", "offset": -100},
        ]})
        self.assertEqual([s.time for s in stops], [0, 500, 800])
        points = web.scroll_points(stops, [800, 1200, [[0, 100], [900, 200]]])
        self.assertEqual([p.y for p in points], [0, 925, 1200])
        self.assertEqual(web.scroll_position(web.scroll_points(stops, [800, 0, [[0, 100], [0, 200]]]), 700), 0)

    def test_easing_before_after_and_exact_stops(self):
        for mode, expected in [("linear", 250), ("easeIn", 62.5), ("easeOut", 437.5),
                               ("easeInOut", 156.25), ("hold", 0)]:
            stops = web.web_stops({"stops": [{"time": 100, "position": 0, "easing": mode},
                                              {"time": 1100, "position": 100}, {"time": 2100, "position": 0}]})
            points = web.scroll_points(stops, [600, 1000, []])
            self.assertEqual([web.scroll_position(points, t) for t in (0, 100, 350, 1100, 1600, 3000)],
                             [0, 0, expected, 1000, 500, 0])

    def test_directed_timing_is_relative_to_the_trim(self):
        stops = web.web_stops({"selector": "ignored", "stops": [
            {"time": 0, "position": 0, "easing": "linear"}, {"time": 1000, "selector": "#demo"},
        ]})
        for fps in (24, 30, 60, 120):
            page = mock.Mock()
            page.layout.return_value = [600, 1400, [[1200, 200]]]
            step = web.film(page, fps, 2 * fps, True, stops, 500)
            for i in (0, fps // 2, fps, 3 * fps // 2):
                step(i)
            page.layout.assert_called_once_with(["#demo"])
            delta = f"{1000 / fps:.4f}"
            self.assertEqual([c.args[0] for c in page.js.call_args_list], [
                "__crimson.hold()", "__crimson.step(0.0000, 0.00)", f"__crimson.step({delta}, 0.00)",
                f"__crimson.step({delta}, 500.00)", f"__crimson.step({delta}, 1000.00)",
            ])

    def test_legacy_hold_and_scroll_are_unchanged(self):
        for empty in ({}, None, {"stops": []}):
            self.assertEqual(web.web_stops(empty), [])
        for hold in (False, True):
            page = mock.Mock()
            page.js.side_effect = lambda expr: [200, 3000, 1000] if "__page.scroller()" in expr else None
            step = web.film(page, 30, 60, hold, [])
            step(0)
            step(59)
            page.layout.assert_not_called()
            self.assertEqual([c.args[0] for c in page.js.call_args_list[-2:]], [
                "__crimson.step(0.0000, null)" if hold else "__crimson.step(0.0000, 200.00)",
                "__crimson.step(33.3333, null)" if hold else "__crimson.step(33.3333, 1440.00)",
            ])

    def test_invalid_motion_is_not_executed(self):
        good = {"time": 0, "position": 25}
        invalid = [[], "bad", True, {"selector": ""}, {"selector": "#x" * 257}, {"selector": "x\0"},
                   {"script": "alert(1)"}, {"offset": float("nan")}, {"align": 101}, {"stops": 2},
                   {"stops": [good] * 65}, {"stops": [good, good]}]
        for bad in [None, {}, {"time": 0}, {"time": 0, "selector": " "}, dict(good, time=0.5),
                    dict(good, time=-1), dict(good, time=86400001), dict(good, position=True),
                    dict(good, position=101), dict(good, position=-2), dict(good, selector="#demo"),
                    dict(good, easing="bad"), dict(good, click=True), dict(good, offset=float("inf"))]:
            invalid.append({"stops": [bad]})
        for plan in invalid:
            with self.subTest(plan=plan), self.assertRaises(web.Problem):
                web.web_stops(plan)

    def test_missing_hidden_and_untrusted_geometry(self):
        stops = web.web_stops({"selector": "#pricing"})
        for box in ("missing", "invalid", "outside", "hidden", "fixed", None, {}, [float("inf"), 20], ["5", 3]):
            with self.subTest(box=box), self.assertRaises(web.Problem):
                web.scroll_points(stops, [800, 1200, [box]])
        for layout in (None, [], [100, 100, []], [-1, 2, [[0, 1]]], [100, "0", [[2, 1]]]):
            with self.assertRaises(web.Problem):
                web.scroll_points(stops, layout)

    def test_selector_is_an_argument_and_never_source(self):
        page = mock.Mock()
        selectors = ['[data-name="café"]', "') ; example() //"]
        layout = [100, 300, [[0, 10], [90, 50]]]
        page.do.side_effect = [{"result": {"objectId": "object"}}, {"result": {"value": layout}}, {}]
        self.assertEqual(web.Chrome.layout(page, selectors), layout)
        call = page.do.call_args_list[1]
        self.assertEqual(call.kwargs["arguments"], [{"value": selectors}])
        self.assertNotIn(selectors[1], call.kwargs["functionDeclaration"])
        page.do.assert_called_with("Runtime.releaseObject", objectId="object")

    @unittest.skipUnless(shutil.which("node"), "Node.js needed for the synthetic layout test")
    def test_layout_in_a_document_and_nested_scroller(self):
        # Run only the recorder's layout function against a tiny in-memory DOM.
        script = "const window = {};\n" + web.PAGE + """
          const innerHeight = 600, getComputedStyle = node => node;
          const root = {scrollTop: 100, scrollHeight: 2000, contains: () => true};
          const nested = {scrollTop: 40, scrollHeight: 1450, clientHeight: 450, clientTop: 2,
                          overflowY: "auto", contains: () => true, getBoundingClientRect: () => ({top: 50})};
          const document = {
            scrollingElement: root, querySelectorAll: () => [nested],
            querySelector(selector) {
              if (selector === "!") throw new SyntaxError();
              if (selector !== "#box") return null;
              return {getBoundingClientRect: () => ({top: 290, width: 200, height: 80})};
            }
          };
          const a = window.__page.layout(["#box", "!", ".missing"]);
          root.scrollHeight = 600;
          const b = window.__page.layout(["#box"]);
          console.log(JSON.stringify([a,b]));
        """
        output = subprocess.check_output(["node"], input=script, text=True, timeout=10)
        self.assertEqual(json.loads(output), [[600, 1400, [[390, 80], "invalid", "missing"]], [450, 1000, [[278, 80]]]])

    def test_cli_validates_before_starting_capture(self):
        film = ["film", "https://example.invalid", "out.mp4", "3840x2160", "60", "180"]
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(web, "Chrome") as chrome:
            path = Path(folder) / "motion.json"
            for text in ("{", "{}", " " * 262145):
                path.write_text(text)
                if text == "{}":
                    self.assertEqual(web.load_web_motion(path), [])
                else:
                    with self.assertRaises(web.Problem):
                        web.main(film + ["--web-motion", str(path)])
            path.write_text(json.dumps({"selector": "#demo"}))
            for args in [film + ["--web-motion"], film + ["--web-start-ms", "5"],
                         film + ["--web-motion", str(path), "--web-start-ms", "NaN"],
                         ["scene", str(path), *film[2:], "--web-motion", str(path)],
                         [*film[:3], "0x200", "30", "20"], [*film[:4], "0", "20"]]:
                with self.assertRaises(web.Problem):
                    web.main(args)
            chrome.assert_not_called()
            chrome.return_value.layout.return_value = [600, 1200, [[900, 120]]]
            with mock.patch.object(web, "write") as write:
                web.main(film + ["--web-motion", str(path), "--web-start-ms", "-50", "--hold"])
            self.assertTrue(chrome.return_value.open.call_args.kwargs["directed"])
            self.assertEqual(write.call_args.args[3:7], (3840, 2160, 60, 180))
            chrome.return_value.close.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
