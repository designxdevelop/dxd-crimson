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

    def test_a_quiet_page_starts_from_rest(self):
        page = mock.Mock()
        page.js.side_effect = lambda expr: [200, 3000, 1000] if "__page.scroller()" in expr else None
        step = web.film(page, 30, 151, False, glide=(0.2, 0))
        page.js.reset_mock()
        for i in range(151):
            step(i)
        at = [float(c.args[0].split(", ")[1][:-1]) for c in page.js.call_args_list]
        moves = [b - a for a, b in zip(at, at[1:])]
        self.assertEqual((at[0], at[75], at[150]), (200, 703.33, 1206.67))
        self.assertTrue(moves[0] < 0.2 and moves[-1] < 0.2 and 10 < max(moves) < 10.1)

    @unittest.skipUnless(shutil.which("node"), "Node.js needed for the soft title")
    def test_a_soft_title_comes_up_line_by_line_and_rests(self):
        # The scene itself on a DOM that knows two words to a line. Only fast music makes a scene jump, and never a title.
        page = (Path(web.__file__).parent / "scene.html").read_text()
        script = "const scene = " + json.dumps(page.split("<script>")[1].split("</script>")[0]) + """;
          const node = () => ({ style: {}, children: [], offsetHeight: 10, offsetWidth: 10, decode: async () => {},
                                append(d) { if (d.style) { d.offsetTop = 10 * (this.children.length >> 1); this.children.push(d); } },
                                getContext: () => ({ measureText: () => ({ width: 1 }) }) });
          async function film(params) {
            const document = { createElement: node, documentElement: node(), body: node(), images: [] };
            const window = { PARAMS: { width: 1920, height: 1080, seconds: 6, bg: "#000000", ink: "#ffffff", accent: "#ff0000", sub: "", ...params } };
            new Function("window", "document", scene)(window, document);
            await window.start(1);
            const layer = document.body.children[0], all = [];
            for (let i = 0; i < 180; i++) {
              window.frame(i / 30, 1 / 30);
              const title = layer.children[0], scale = d => +d.style.transform.match(/scale\\(([\\d.]+)\\)/)[1];
              all.push(params.look === "soft" ? { jump: scale(layer), drift: scale(title), parts: [...title.children[0].children, title.children[1]].map(d => [d.style.opacity, parseFloat(d.style.transform.split("(")[1])]) } : scale(layer));
            }
            return all;
          }
          (async () => {
            console.log(JSON.stringify([await film({ look: "soft", text: "One two three four", sub: "A second line", pulse: 0.5 }),
                                        await film({ look: "rows", text: "Two words", pulse: 0 }), await film({ look: "rows", text: "Two words", pulse: 0.5 })]));
          })();
        """
        soft, quiet, fast = json.loads(subprocess.check_output(["node"], input=script, text=True, timeout=30))
        self.assertEqual({f["jump"] for f in soft} | set(quiet), {1})
        self.assertAlmostEqual(max(fast), 1.035)
        self.assertEqual([p[0] for p in soft[0]["parts"]], [0] * 5)
        first, second, below = soft[12]["parts"][0], soft[24]["parts"][2], soft[24]["parts"][4]
        self.assertTrue(first[0] > 0.6 and soft[12]["parts"][2][0] == 0 and second[0] > below[0] == 0)
        # All of it stands before half of the clip is over, and nothing ever jumps.
        self.assertEqual({tuple(map(tuple, f["parts"])) for f in soft[90:]}, {((1, 0),) * 4 + ((0.7, 0),)})
        for a, b in zip(soft, soft[1:]):
            self.assertTrue(0 < b["drift"] - a["drift"] < 0.0002)
            for p, q in zip(a["parts"], b["parts"]):
                self.assertTrue(0 <= q[0] - p[0] < 0.1 and q[1] <= p[1])

    @unittest.skipUnless(shutil.which("node"), "Node.js needed for website presentation scenes")
    def test_website_looks_do_not_pulse_and_animate_smoothly(self):
        script = f"""
          const fs = require("fs");
          const html = fs.readFileSync({json.dumps(str(Path(__file__).resolve().parents[1] / "bridges" / "web" / "scene.html"))}, "utf8");
          const scene = html.split("<script>")[1].split("</script>")[0];
          const node = tag => ({{
            tag, style: {{}}, children: [], textContent: "", offsetHeight: 3200,
            append(child) {{ this.children.push(child); }},
            decode: () => Promise.resolve(),
            getContext: () => ({{ measureText: () => ({{ width: 1 }}) }}),
          }});
          async function run(look, width, height, bg) {{
            const imgs = [];
            const createElement = tag => {{
              const el = node(tag);
              if (tag === "img") imgs.push(el);
              return el;
            }};
            const document = {{ createElement, documentElement: node("html"), body: node("body"), images: imgs }};
            const window = {{ PARAMS: {{
              look, width, height, seconds: 4, bg, ink: "#ffffff", accent: "#ff2e4c",
              pulse: 0.46875, side: 1, start: 0, url: "https://www.example.com/work",
              pages: ["https://www.example.com/work"], pictures: ["file:///p0.png", "file:///p1.png"],
            }} }};
            new Function("window", "document", scene)(window, document);
            await window.start(6);
            const layer = document.body.children[0];
            const scales = [];
            const frames = [];
            for (let i = 0; i <= 24; i++) {{
              window.frame(i * 4 / 24, 1 / 30);
              const m = layer.style.transform.match(/scale\\(([\\d.]+)\\)/);
              scales.push(m ? +m[1] : -1);
              const plane = layer.children[0];
              frames.push(plane.style.transform || "");
            }}
            const text = JSON.stringify(layer);
            return {{ scales, first: frames[0], mid: frames[12], last: frames[24], hasHost: text.includes("example.com") }};
          }}
          (async () => {{
            const out = {{}};
            for (const look of ["browser", "showcase", "focus", "drift", "fly", "wall"]) {{
              out[look] = await run(look, 1920, 1080, "#0b0b10");
            }}
            out.browserLight = await run("browser", 1080, 1920, "#f5f5f5");
            console.log(JSON.stringify(out));
          }})();
        """
        data = json.loads(subprocess.check_output(["node"], input=script, text=True, timeout=30))
        for look in ("browser", "showcase", "focus", "drift", "fly", "wall"):
            self.assertEqual(set(data[look]["scales"]), {1}, f"{look} should never pulse on the beat")
            self.assertNotEqual(data[look]["first"], data[look]["last"], f"{look} should animate smoothly")
        self.assertTrue(data["browser"]["hasHost"])
        self.assertEqual(set(data["browserLight"]["scales"]), {1})
        self.assertNotEqual(data["browserLight"]["first"], data["browserLight"]["last"])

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

    @unittest.skipUnless(shutil.which("node"), "Node.js needed for the wall of pages")
    def test_a_wall_of_pages_stays_full(self):
        # The scene itself, on a DOM that only remembers what was asked of it. Every point of the screen is
        # followed back onto the tilted wall, where a page or the gap next to one has to be.
        page = (Path(web.__file__).parent / "scene.html").read_text()
        script = "const scene = " + json.dumps(page.split("<script>")[1].split("</script>")[0]) + """;
          const node = () => ({ style: {}, children: [], append(d) { this.children.push(d); }, decode: async () => {},
                                getContext: () => ({ measureText: () => ({ width: 1 }) }) });
          const px = v => parseFloat(v || 0), deg = Math.PI / 180, problems = new Set();
          async function check(width, height, seconds, pages) {
            const document = { createElement: node, documentElement: node(), body: node(), images: [] };
            const window = { PARAMS: { look: "wall", width, height, seconds, bg: "#000000", ink: "#ffffff", accent: "#ff0000",
                                       pictures: Array.from({ length: pages }, (_, i) => `page ${i}`) } };
            new Function("window", "document", scene)(window, document);
            await window.start(1);
            const say = what => problems.add(`${what}: ${width}x${height}, ${seconds} s, ${pages} pages`), shown = new Set();
            for (let i = 0, last = Math.round(seconds * 30) - 1; i <= last; i += i < last && i + 7 > last ? last - i : 7) {
              window.frame(i / 30, 1 / 30);
              const plane = document.body.children[0].children[0], [D, z, a, b] = plane.style.transform.match(/-?[\\d.]+(?=px|deg)/g).map(Number);
              const middle = [px(plane.style.left) + px(plane.style.width) / 2, px(plane.style.top) + px(plane.style.height) / 2];
              const stacks = plane.children.map(s => s.children.map(img => ({
                w: px(img.style.width), h: px(img.style.height), src: img.src,
                x: px(plane.style.left) + px(s.style.left) + px(img.style.width) / 2 - middle[0],
                y: px(plane.style.top) + px(img.style.top) + px(s.style.transform.split("(")[1]) + px(img.style.height) / 2 - middle[1],
              })).sort((p, q) => p.y - q.y));
              const { w, h } = stacks[0][0], gap = w * 0.055;
              for (let u = 0; u <= 8; u++) for (let v = 0; v <= 8; v++) {
                const sx = (u / 8 - 0.5) * width, sy = (v / 8 - 0.5) * height;
                const y1 = sy * (D - z) / (D * Math.cos(a * deg) + sy * Math.sin(a * deg)), x1 = sx * (D - z - y1 * Math.sin(a * deg)) / D;
                const x = x1 * Math.cos(b * deg) + y1 * Math.sin(b * deg), y = y1 * Math.cos(b * deg) - x1 * Math.sin(b * deg);
                const at = stacks.flat().find(p => Math.abs(p.x - x) <= (w + gap) / 2 + 1 && Math.abs(p.y - y) <= (h + gap) / 2 + 1);
                if (at) shown.add(at.src); else say("bare ground");
              }
              // A page is never next to itself: not in its stack, and with four or more not beside it either.
              stacks.forEach((s, c) => s.forEach((p, r) => {
                if (r && s[r - 1].src === p.src) say("a page under itself");
                if (pages > 3 && c && stacks[c - 1].some(q => q.src === p.src && Math.abs(q.y - p.y) < h)) say("a page beside itself");
              }));
            }
            if (shown.size < pages) say(`only ${shown.size} pages shown`);
          }
          (async () => {
            for (const [w, h] of [[1920, 1080], [1920, 970], [1080, 1920], [1080, 1350], [1080, 1080]])
              for (const seconds of [1.9, 3, 5, 8, 60]) for (const pages of [2, 3, 4, 7, 8, 10]) await check(w, h, seconds, pages);
            console.log(JSON.stringify([...problems]));
          })();
        """
        output = subprocess.check_output(["node"], input=script, text=True, timeout=60)
        self.assertEqual(json.loads(output), [])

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
                         film + ["--glide", "fast"], film + ["--glide", "0.5"],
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
            with mock.patch.object(web, "write"), mock.patch.object(web, "film") as take:
                web.main(film + ["--glide", "0.16,0"])
            self.assertEqual(take.call_args.args[-1], [0.16, 0])


if __name__ == "__main__":
    unittest.main()
