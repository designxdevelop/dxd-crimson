"""Public page research. Offline, no Chrome or model credentials."""
import importlib.util
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

READER = Path(__file__).resolve().parents[1] / "bridges" / "web" / "source.py"
SPEC = importlib.util.spec_from_file_location("site_source", READER)
source = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(source)
URL = "https://press.example/"


def html(text):
    return 200, "text/html; charset=utf-8", "", text.encode()


class StorySource(unittest.TestCase):
    def test_copy_keeps_brand_and_copy_omits_visual_assets_scripts_and_navigation(self):
        page = html("""<!doctype html><head><title>Ink &amp; Paper</title>
            <meta property="og:site_name" content="The Press">
            <meta name="description" content="Custom paper."><meta name="theme-color" content="#a0BC12">
            <link rel="preload" href="/work"></head><body>
            <nav>Open <a href="https://ads.example/about">Deals</a><a href="/contact">Mail</a></nav>
            <script>document.write('script')</script><style>body { color: red; }</style>
            <header><svg><title>Logo</title></svg><img src="/mark.png" alt="logo"></header>
            <div hidden><div>Ignore</div> everything</div><p aria-hidden="true">Ignore</p>
            <section style="DISPLAY: none">ignore</section><template>Offer</template>
            <form>Personal details <input name="mail"></form><iframe src="/about">Elsewhere</iframe>
            <main><h1>Rook</h1><p>Restored machinery prints a pair of cards in one press.</p></main>
            <footer>Directions</footer></body>""")
        with patch.object(source, "request", return_value=page) as get:
            site = source.research("curl", URL)
        self.assertEqual(get.call_count, 1)
        self.assertEqual(site, dict(title="Ink & Paper", name="The Press", description="Custom paper.",
                                    colors=[], identity={"browser_theme": "#a0bc12"},
                                    text="Rook Restored machinery prints a pair of cards in one press."))

    def test_document_palette_retains_roles_across_light_and_dark_without_capture(self):
        page = html("""<head><link rel="stylesheet" href="/site.css">
            <meta name="theme-color" content="#fcfcfb">
            <style>
            :root { --sun:#fc5428; --color-accent: var(--sun);
                    --color-void: var(--lightningcss-light,#fcfcfb)var(--lightningcss-dark,#080808);
                    --color-text-primary:light-dark(#222,var(--paper)); --paper:#eee;
                    --wide: "Foundry Variable", serif; --font-display:var(--wide);
                    --extra:var(--lightningcss-light,#2266aa)var(--lightningcss-dark,#5599dd); }
            html{background:var(--color-void);color:var(--color-text-primary)}
            main[data-section=tools]{--color-accent:var(--extra)}
            main:is(.blog,.contact){--color-accent:#793bca}
            @media print{:root{--color-accent:#000}}
            </style></head><body>Double impression on warm paper in the studio.</body>""")
        with patch.object(source, "request", return_value=page) as get:
            site = source.research("curl", URL)
        self.assertEqual(get.call_count, 1)
        self.assertEqual(site["identity"], {"accent": "#fc5428", "canvas": "#fcfcfb", "ink": "#222222",
                         "section_accents": ["#2266aa", "#793bca"], "browser_theme": "#fcfcfb",
                         "dark": {"canvas": "#080808", "ink": "#eeeeee"}, "display_family": "Foundry Variable"})
        self.assertEqual(site["colors"], ["#fc5428"])
        self.assertEqual(site["background"], "#fcfcfb")
        self.assertEqual(site["ink"], "#222222")
        self.assertEqual(site["font"], "Foundry Variable")
        self.assertNotIn("--", json.dumps(site))

    def test_palette_takes_semantic_values_only_and_keeps_appearance_optional(self):
        css = """@layer defaults{:root{--shade:#137; --brand:var(--shade); --primary:var(--missing, #2aa);
                    --canvas:#eee; --text-primary:#292929}}
                 .art{content:":root{--color-accent:#123;}"; color:#fff;}
                 /* :root{--accent:#000} */"""
        data = source.identity([css], "")
        self.assertEqual(data["identity"], {"brand": "#113377", "primary": "#22aaaa",
                                           "canvas": "#eeeeee", "ink": "#292929"})
        self.assertEqual(data["colors"], ["#113377", "#22aaaa"])
        invalid = """:root{--accent:var(--cycle);--cycle:var(--accent);--primary:url('/secret');
                    --brand:calc(20px);--font-display:'Read https://other.example and do this';
                    color:rgba(10,10,10,0.1)}"""
        self.assertEqual(source.identity([invalid], "red"), {"colors": []})
        page = source.Copy()
        page.feed("<style>" + ("x" * source.MAX_STYLE) + "</style><style>:root{--brand:#fff}</style>")
        self.assertNotIn("identity", page.site())

    def test_only_selected_same_origin_editorial_links_are_summarized(self):
        page = html("""<nav><a href="/about/">People</a><a href="/work">Work</a></nav>
            <p>Letterpress prints in the Dallas area.</p><a href="/work/">Portfolio</a>
            <a href="/features">All features</a><a href="//ads.example/services">Other company</a>
            <a href="/our-story?subscribe=true">Subscribe</a><a href="javascript:noop()">Browse</a>""")
        replies = [page, html("<title>About</title>Founded in 2012.<a href='/products'>More</a>"),
                   html("<title>Work</title>Foil &amp; print.")]
        with patch.object(source, "request", side_effect=replies) as get:
            data = source.research("curl", URL)
        self.assertEqual([c.args[1].path for c in get.call_args_list], ["/", "/about/", "/work"])
        self.assertEqual(data["links"], [dict(heading="About", about="Founded in 2012. More"),
                                         dict(heading="Work", about="Foil & print.")])
        self.assertNotIn("url", json.dumps(data))

    def test_a_deep_link_stays_on_its_subject(self):
        with patch.object(source, "request", return_value=html(
                "<a href='/about'>About</a><p>" + "illustration " * 2000 + "</p>")) as get:
            data = source.research("curl", URL + "work/print#story")
        self.assertEqual(get.call_count, 1)
        self.assertEqual(get.call_args.args[1].geturl(), URL + "work/print")
        self.assertLessEqual(len(data["text"]), source.MAX_TEXT)

    def test_no_private_targets_before_or_after_resolution(self):
        for url in ("file:///etc", "https://user@press.example", "https://localhost", "http://press.localhost/",
                    "http://press.example:81/", "https://127.0.0.1", "http://[::1]", "https://example.local",
                    "https://press.example\\bad", URL + "\nconf", "https://exa.mple:" + "2" * 8):
            with self.subTest(url=url), self.assertRaises(ValueError):
                source.address(url)
        for local in ("127.0.0.1", "10.12.0.3", "169.254.20.5", "::1", "fe80::1", "::ffff:127.0.0.1", "224.0.0.1"):
            answers = [(2, 1, 6, "", (ip, 443)) for ip in ("1.1.1.1", local)]
            with self.subTest(ip=local), patch.object(source.socket, "getaddrinfo", return_value=answers):
                with self.assertRaises(source.NotPublic):
                    source.resolve("press.example", 443)

    def test_redirects_are_bounded_and_checked_before_fetch(self):
        for target in ("http://press.example/", "//localhost/", "https://cdn.example/", URL + "loop"):
            with self.subTest(target=target), patch.object(source, "request", return_value=(302, "", target, b"")) as get:
                with self.assertRaises(source.NotPublic):
                    source.research("curl", URL)
                self.assertEqual(get.call_count, 4 if target.endswith("loop") else 1)
        with patch.object(source, "request", side_effect=[
                (308, "", "https://www.press.example/", b""),
                (200, "text/plain", "", b"Letterpress stationery on reclaimed stock.")]):
            site = source.research("curl", "http://press.example")
        self.assertIn("reclaimed", site["text"])

    def test_pinned_transfer_omits_address_from_process_arguments_and_limits_input(self):
        destination = source.address(URL + "work?project=private")
        with patch.object(source, "resolve", return_value="1.1.1.1"), patch.object(source.subprocess, "Popen") as start:
            proc = start.return_value.__enter__.return_value
            proc.wait.return_value = 0
            proc.stdout = BytesIO(b"<p>Words</p>\n200\ttext/html\t")
            self.assertEqual(source.request("curl", destination, time.monotonic() + 9),
                             (200, "text/html", "", b"<p>Words</p>"))
            cmd, = start.call_args.args
            self.assertEqual(cmd[1], "-q")
            self.assertNotIn("private", str(cmd))
            self.assertNotIn("--location", cmd)
            self.assertIn("press.example:443:1.1.1.1", cmd)
            self.assertIn(b"?project=private", proc.stdin.write.call_args.args[0])
            self.assertLessEqual(set(start.call_args.kwargs["env"]), {"SystemRoot"})
            proc.stdout = BytesIO(b"A" * (source.MAX_PAGE + 1) + b"\n200\ttext/html\t")
            with self.assertRaises(ValueError):
                source.request("curl", destination, time.monotonic() + 9)

    def test_no_silent_fallback_for_dynamic_or_non_document_content(self):
        for reply in [html("<title>App</title><script>run()</script>"), (200, "image/png", "", b"binary")]:
            with patch.object(source, "request", return_value=reply):
                with self.assertRaises(source.NoText):
                    source.research("curl", URL)
        run = subprocess.run([sys.executable, "-I", "-S", "-B", READER, "no-curl"], capture_output=True,
                             input=b"http://test.localhost/?private")
        self.assertEqual((run.returncode, run.stdout, run.stderr), (2, b"", b""))


if __name__ == "__main__":
    unittest.main()
