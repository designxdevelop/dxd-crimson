#!/usr/bin/env python3
"""Films a real web page with headless Chrome, takes a picture of it, or reads it.

    record.py read  URL [--logo OUT.png]            what the page says: words, links, colors, as JSON
    record.py still URL OUT.png WxH [--dark]
    record.py film  URL OUT.mp4 WxH FPS FRAMES [--dark] [--hold] [--words STRIP.png --ground #rrggbb] [--ffmpeg PATH]
    record.py scene LOOK.json OUT.mp4 WxH FPS FRAMES [--dark] [--words STRIP.png --ground #rrggbb] [--ffmpeg PATH]

Filming scrolls down from the top, or from the #part the address names; --hold stays put. The strip with
the words goes under the page, which gets the rest of the picture. A scene is moving type or moving
pages, drawn by scene.html; its "pages" are photographed first. While it films, the page's clock only
moves between two pictures, so animation comes out smooth however long a picture takes. Chrome runs with an empty profile of its own, declines cookies, and is gone afterwards.
"""
import base64, json, os, re, select, shutil, struct, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

CHROMES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
]


class Problem(Exception):
    pass


# Runs before the page's own code and puts a clock of ours under everything the page animates with.
CLOCK = r"""
(() => {
  const real = { now: performance.now.bind(performance), raf: requestAnimationFrame.bind(window),
                 set: setTimeout.bind(window), clear: clearTimeout.bind(window) };
  const born = Date.now() - real.now(), RealDate = Date;
  let held = null, last = 1e6;
  const now = () => held === null ? real.now() : held;
  performance.now = now;
  window.Date = new Proxy(RealDate, {
    construct: (D, a) => a.length ? new D(...a) : new D(born + now()),
    apply: D => new D(born + now()).toString(),
    get: (D, k) => k === 'now' ? () => Math.floor(born + now()) : D[k],
  });

  const timers = new Map(), frames = new Map();
  const arm = (id, t) => { if (held === null) t.real = real.set(() => fire(id), Math.max(0, t.at - now())); };
  const fire = id => {
    const t = timers.get(id);
    if (!t) return;
    if (t.every) { t.at += t.every; arm(id, t); } else timers.delete(id);
    try { typeof t.fn === 'function' ? t.fn(...t.args) : (0, eval)(t.fn); } catch (e) { console.error(e); }
  };
  const later = every => (fn, ms, ...args) => {
    const wait = Math.max(+ms || 0, every ? 4 : 0), id = ++last, t = { fn, args, at: now() + wait, every: every ? wait : 0 };
    timers.set(id, t);
    arm(id, t);
    return id;
  };
  window.setTimeout = later(false);
  window.setInterval = later(true);
  window.clearTimeout = window.clearInterval = id => { const t = timers.get(id); if (t) { real.clear(t.real); timers.delete(id); } };
  window.requestAnimationFrame = fn => {
    const id = ++last;
    frames.set(id, fn);
    if (held === null) real.raf(() => { if (held === null && frames.delete(id)) fn(now()); });
    return id;
  };
  window.cancelAnimationFrame = id => { frames.delete(id); };

  const mine = new WeakSet();
  const animations = dt => {
    for (const a of document.getAnimations()) {
      // Scroll-driven animations follow the scrolling by themselves.
      if (a.timeline !== document.timeline || !a.effect) continue;
      if (!mine.has(a)) {
        if (a.playState !== 'running') continue;
        mine.add(a);
        a.pause();
        if (dt) a.currentTime = Math.min(a.currentTime || 0, dt);
        continue;
      }
      const t = (a.currentTime || 0) + dt * a.playbackRate;
      if (t >= a.effect.getComputedTiming().endTime) a.finish(); else a.currentTime = t;
    }
  };
  const films = dt => Promise.all([...document.querySelectorAll('video')].map(v => {
    const r = v.getBoundingClientRect();
    if (v.readyState < 2 || (v.paused && !mine.has(v)) || r.bottom < 0 || r.top > innerHeight) return;
    if (!mine.has(v)) { mine.add(v); v.pause(); }
    return new Promise(done => {
      v.addEventListener('seeked', done, { once: true });
      real.set(done, 400);
      v.currentTime = (v.currentTime + dt / 1000) % (v.duration || 1);
    });
  }));

  window.__crimson = {
    hold() { held = real.now(); for (const t of timers.values()) real.clear(t.real); animations(0); },
    async step(dt, y) {
      held += dt;
      for (let n = 0; n < 200; n++) {
        let next = null;
        for (const [id, t] of timers) if (t.at <= held && (!next || t.at < timers.get(next).at)) next = id;
        if (!next) break;
        fire(next);
      }
      if (y !== null) __page.glide(y);
      const due = [...frames.values()];
      frames.clear();
      for (const fn of due) try { fn(held); } catch (e) { console.error(e); }
      animations(dt);
      await films(dt);
    },
  };
})();
"""

# What we ask of a page once it is there. Set up with the clock, so that a page that moves on to another still has it.
PAGE = r"""
window.__page = {
  scroller() {
    const d = document.scrollingElement || document.documentElement;
    if (d.scrollHeight > innerHeight + 40) return d;
    const inner = [...document.querySelectorAll('body *')].filter(e => e.scrollHeight > e.clientHeight + 40 && e.clientHeight > innerHeight / 2 && /auto|scroll/.test(getComputedStyle(e).overflowY));
    return inner[0] || d;
  },
  // Says no to cookies the way a visitor would, and hides the question when there is no such button.
  decline() {
    const asks = /cookie|consent|analytics|tracking|privacy/i, no = /^(decline|reject|refuse|deny|disagree|no,? thank|(only|use|accept|allow) (strictly )?(necessary|essential|required)|(strictly )?(necessary|essential|required)( cookies)? only|continue without)/i;
    const boxes = [...document.querySelectorAll('body *')].filter(e => {
      const s = getComputedStyle(e);
      return (s.position === 'fixed' || s.position === 'sticky' || e.getAttribute('role') === 'dialog') && s.visibility !== 'hidden' && e.offsetHeight > 0 && e.innerText.length < 4000 && asks.test(e.innerText);
    });
    for (const box of boxes) {
      const button = [...box.querySelectorAll('button, [role=button], a, input[type=button]')].find(b => no.test((b.innerText || b.value || '').trim()));
      if (button) { button.click(); return 'declined'; }
    }
    for (const box of boxes) if (!box.querySelector('nav')) box.style.setProperty('display', 'none', 'important');
    return boxes.length ? 'hidden' : '';
  },
  // A film of a page is not a recording of a browser: no player buttons, and no menu that stays on top.
  tidy(hold) {
    for (const v of document.querySelectorAll('video')) v.controls = false;
    if (hold) return;
    for (const e of document.querySelectorAll('body *')) {
      const s = getComputedStyle(e), r = e.getBoundingClientRect();
      const bar = r.width > innerWidth * 0.6 && r.height > 0 && r.height < innerHeight * 0.3 && (r.top < 3 || r.bottom > innerHeight - 3);
      // Chat bubbles and offers sit in a corner at the bottom.
      const bubble = s.position === 'fixed' && r.width > 0 && r.width < innerWidth * 0.5 && r.height < innerHeight * 0.7 && r.bottom > innerHeight * 0.9 && (r.left < innerWidth * 0.06 || r.right > innerWidth * 0.94);
      if (((s.position === 'fixed' || s.position === 'sticky') && bar) || bubble)
        e.style.setProperty('display', 'none', 'important');
    }
  },
  large() {
    return [...document.querySelectorAll('img, video, canvas')].map(e => [e, e.getBoundingClientRect()])
      .filter(([, r]) => r.width > innerWidth * 0.45 && r.height > innerHeight * 0.35 && r.top < innerHeight * 1.6).sort((a, b) => a[1].top - b[1].top)[0];
  },
  // A page with one large picture near the top is about what is in it. The film shows that, as wide as it is
  // itself, and not the captions around it. Says how much of it is below the edge, or null when there is none
  // or it would not fill the film.
  only() {
    const [e, r] = __page.large() || [];
    if (!e || r.height / r.width < innerHeight / innerWidth) return null;
    if (e.srcset) e.sizes = '100vw';
    e.popover = 'manual';
    e.showPopover();
    for (const [k, v] of Object.entries({ position: 'fixed', inset: '0 auto auto 0', width: '100vw', height: 'auto', 'aspect-ratio': `${r.width} / ${r.height}`, 'max-width': 'none', 'max-height': 'none', margin: 0, padding: 0, border: 0, 'border-radius': 0, 'object-fit': 'cover', opacity: 1, transform: 'none', filter: 'none', transition: 'none' })) e.style.setProperty(k, v, 'important');
    __page.alone = e;
    // A recording is shown from its start.
    if (e.tagName === 'VIDEO') e.currentTime = 0;
    return e.getBoundingClientRect().height - innerHeight;
  },
  glide(y) {
    if (__page.alone) __page.alone.style.setProperty('transform', `translateY(${-y}px)`, 'important');
    else __page.scroller().scrollTo({ top: y, behavior: 'instant' });
  },
  // Where a film that moves begins: at the first large picture, when it is near the top. The name of a page is
  // in the clip's own words.
  opening() {
    const from = __page.scroller().scrollTop;
    if (from > 0) return from;
    const big = __page.large();
    return big ? Math.max(0, Math.round(big[1].top - innerHeight * 0.1)) : 0;
  },
  // Leaves nothing visible but the logo, and says where it is.
  logo() {
    const home = a => { const u = new URL(a.href, location.href); return u.origin === location.origin && u.pathname.length < 2 && !a.getAttribute('href').startsWith('#'); };
    const drawn = e => { const r = e.getBoundingClientRect(); return r.width > 14 && r.height > 8 && r.top < 200 && r.width < innerWidth * 0.6; };
    const logo = [...document.querySelectorAll('a[href]')].find(a => home(a) && drawn(a)) || [...document.querySelectorAll('header svg, header img, nav svg, nav img')].find(e => drawn(e) && !e.closest('button, [role=button]'));
    if (!logo) return null;
    // The link may be larger than what is in it.
    const parts = [...logo.querySelectorAll('svg, img')], words = document.createRange();
    words.selectNodeContents(logo);
    const boxes = [...parts.map(p => p.getBoundingClientRect()), ...(logo.matches('a') ? words.getClientRects() : [logo.getBoundingClientRect()])].filter(r => r.width > 1 && r.height > 1);
    if (!boxes.length) return null;
    const x = Math.max(0, Math.min(...boxes.map(r => r.left)) - 8), y = Math.max(0, Math.min(...boxes.map(r => r.top)) - 8);
    const st = document.createElement('style');
    st.textContent = 'html, body { background: transparent !important } * { visibility: hidden !important } [data-logo], [data-logo] * { visibility: visible !important }';
    logo.dataset.logo = '';
    document.head.append(st);
    return { x: x + scrollX, y: y + scrollY, width: Math.max(...boxes.map(r => r.right)) + 8 - x, height: Math.max(...boxes.map(r => r.bottom)) + 8 - y };
  },
  // The part of a picture of `at` that has something on it.
  async trim(png, at) {
    const pic = await __page.pixels(png), d = pic.data;
    let l = pic.width, t = pic.height, r = 0, b = 0;
    for (let y = 0; y < pic.height; y++) for (let x = 0; x < pic.width; x++) if (d[4 * (y * pic.width + x) + 3] > 8) { l = Math.min(l, x); r = Math.max(r, x + 1); t = Math.min(t, y); b = Math.max(b, y + 1); }
    const k = at.width / pic.width;
    return r > l && b > t ? { x: at.x + l * k, y: at.y + t * k, width: (r - l) * k, height: (b - t) * k } : null;
  },
  async pixels(png, w, h) {
    const pic = await createImageBitmap(new Blob([Uint8Array.from(atob(png), c => c.charCodeAt(0))], { type: 'image/png' }));
    const pen = new OffscreenCanvas(w || pic.width, h || pic.height).getContext('2d');
    pen.imageSmoothingEnabled = false;
    pen.drawImage(pic, 0, 0, pen.canvas.width, pen.canvas.height);
    return pen.getImageData(0, 0, pen.canvas.width, pen.canvas.height);
  },
  // `png` is what the top of the page looks like.
  async read(png) {
    const pen = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
    const rgba = css => { pen.clearRect(0, 0, 1, 1); pen.fillStyle = '#000'; pen.fillStyle = css; pen.fillRect(0, 0, 1, 1); return pen.getImageData(0, 0, 1, 1).data; };
    const hex = c => '#' + [c[0], c[1], c[2]].map(n => n.toString(16).padStart(2, '0')).join('');
    const seen = new Map();
    const count = (css, weight) => {
      const c = rgba(css);
      if (c[3] < 200) return;
      const hi = Math.max(c[0], c[1], c[2]), lo = Math.min(c[0], c[1], c[2]);
      if (hi > 90 && (hi - lo) / hi > 0.4) seen.set(hex(c), (seen.get(hex(c)) || 0) + weight);
    };
    // The background is the color there is most of; the page's own style often names another.
    const top = (await __page.pixels(png, 160, 100)).data, shades = new Map();
    for (let i = 0; i < top.length; i += 4) { const c = hex(top.subarray(i)); shades.set(c, (shades.get(c) || 0) + 1); }
    const ground = [...shades].sort((a, b) => b[1] - a[1])[0][0];
    const light = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16) / 255).map(v => v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4).reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0.05);
    for (const e of [...document.querySelectorAll('body *')].slice(0, 6000)) {
      const s = getComputedStyle(e), r = e.getBoundingClientRect(), area = Math.min(r.width * r.height, 60000);
      if (!area || s.visibility === 'hidden') continue;
      count(s.backgroundColor, area);
      if (e instanceof SVGElement) count(s.fill, area / 2);
      else if ([...e.childNodes].some(n => n.nodeType === 3 && n.data.trim())) count(s.color, area / 4);
    }
    const title = document.querySelector('h1, h2') || document.body, meta = n => (document.querySelector(`meta[name="${n}"], meta[property="${n}"]`) || {}).content || '';
    let ink = hex(rgba(getComputedStyle(title).color));
    if (Math.max(light(ink), light(ground)) / Math.min(light(ink), light(ground)) < 4) ink = light(ground) > 0.23 ? '#111111' : '#f5f5f5';
    const links = new Map();
    for (const a of document.querySelectorAll('a[href]')) {
      const to = a.href.split('#')[0], words = (a.innerText || a.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim().slice(0, 90);
      if (/^https?:/.test(to) && words && !links.has(to)) links.set(to, words);
    }
    // The pages behind the links, without opening them: what they say in large type and about themselves.
    const pages = [...links].slice(0, 60).map(([url, name]) => ({ name, url }));
    const plain = t => (t || '').replace(/\s+/g, ' ').trim();
    await Promise.all(pages.filter(p => new URL(p.url).origin === location.origin && p.url !== location.href).slice(0, 30).map(async p => {
      try {
        const d = new DOMParser().parseFromString(await (await fetch(p.url, { signal: AbortSignal.timeout(6000) })).text(), 'text/html');
        p.heading = plain((d.querySelector('h1') || {}).textContent).slice(0, 90);
        p.about = plain((d.querySelector('meta[name=description]') || {}).content).slice(0, 200);
        const all = [...(d.querySelector('main') || d.body).querySelectorAll('img, video')];
        p.pictures = all.filter(e => e.tagName === 'VIDEO' || !e.getAttribute('width') || +e.getAttribute('width') >= 800).length;
      } catch (e) { /* the link itself is enough */ }
    }));
    return {
      url: location.href, title: document.title, name: meta('og:site_name'), description: meta('description'),
      text: document.body.innerText.replace(/[ \t]+/g, ' ').replace(/\s*\n\s*/g, '\n').slice(0, 14000),
      links: pages,
      background: ground, ink,
      colors: [...seen].sort((a, b) => b[1] - a[1]).slice(0, 5).map(c => c[0]),
      font: getComputedStyle(title).fontFamily.split(',')[0].replace(/["']/g, '').trim(),
    };
  },
};
"""


class Chrome:
    """A browser of our own, driven over a pipe: nothing listens on the network."""

    def __init__(self):
        binary = os.environ.get("CRIMSON_CHROME") or next((c for c in CHROMES if os.path.exists(c)), None)
        if not binary:
            raise Problem("Google Chrome is not installed. Crimson films websites with it: https://www.google.com/chrome")
        self.profile = tempfile.mkdtemp(prefix="crimson-web-")
        flags = [
            "--headless=new", "--remote-debugging-pipe", "--user-data-dir=" + self.profile, "--no-first-run",
            "--no-default-browser-check", "--disable-extensions", "--disable-background-networking", "--disable-component-update",
            "--disable-sync", "--use-mock-keychain", "--mute-audio", "--hide-scrollbars", "--force-color-profile=srgb",
            "--autoplay-policy=no-user-gesture-required", "about:blank",
        ]
        # Chrome talks on descriptors 3 and 4; the shell turns our two ends of the pipe into those.
        self.p = subprocess.Popen(["/bin/sh", "-c", 'exec "$@" 3<&0 4>&1 </dev/null >/dev/null 2>&1', "sh", binary] + flags, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.n, self.session, self.buf, self.events = 0, None, b"", []
        page = [t for t in self.do("Target.getTargets")["targetInfos"] if t["type"] == "page"][0]
        self.session = self.do("Target.attachToTarget", targetId=page["targetId"], flatten=True)["sessionId"]

    def message(self, until):
        while b"\0" not in self.buf:
            ready, _, _ = select.select([self.p.stdout], [], [], max(0.0, until - time.time()))
            got = os.read(self.p.stdout.fileno(), 1 << 20) if ready else b""
            if not ready:
                raise Problem("the page stopped answering")
            if not got:
                raise Problem("Chrome quit while it was working")
            self.buf += got
        raw, self.buf = self.buf.split(b"\0", 1)
        return json.loads(raw)

    def do(self, method, **params):
        self.n += 1
        msg = {"id": self.n, "method": method, "params": params}
        if self.session:
            msg["sessionId"] = self.session
        self.p.stdin.write(json.dumps(msg).encode() + b"\0")
        self.p.stdin.flush()
        until = time.time() + 45
        while True:
            m = self.message(until)
            if m.get("id") == self.n:
                if "error" in m:
                    raise Problem(m["error"].get("message", "Chrome refused " + method))
                return m["result"]
            if "method" in m:
                self.events.append(m)

    def js(self, code):
        r = self.do("Runtime.evaluate", expression=code, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise Problem("the page failed: " + r["exceptionDetails"].get("exception", {}).get("description", "?").split("\n")[0])
        return r["result"].get("value")

    def wait_for(self, name, seconds):
        until = time.time() + seconds
        while True:
            for m in self.events:
                if m["method"] == "Page.lifecycleEvent" and m["params"]["name"] == name:
                    return True
            try:
                m = self.message(until)
            except Problem:
                if self.p.poll() is not None:
                    raise
                return False
            if "method" in m:
                self.events.append(m)

    def open(self, url, css, w, h, dark):
        k = w / css
        self.do("Page.enable")
        self.do("Page.setLifecycleEventsEnabled", enabled=True)
        self.do("Emulation.setDeviceMetricsOverride", width=css, height=round(h / k), deviceScaleFactor=k, mobile=css < 800)
        self.do("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": "dark" if dark else "light"}])
        self.do("Page.addScriptToEvaluateOnNewDocument", source=CLOCK + PAGE)
        self.events = []
        went = self.do("Page.navigate", url=url)
        if went.get("errorText"):
            raise Problem("%s cannot be opened (%s)" % (url, went["errorText"].replace("net::ERR_", "").replace("_", " ").lower()))
        loader = went.get("loaderId")
        self.events = [m for m in self.events if m["params"].get("loaderId") == loader] if loader else self.events
        self.wait_for("load", 25)
        self.wait_for("networkAlmostIdle", 8)
        self.js("document.querySelectorAll('img[loading=lazy], iframe[loading=lazy]').forEach(e => { e.loading = 'eager'; })")
        self.js("Promise.race([document.fonts.ready.then(() => 1), new Promise(d => setTimeout(d, 4000))])")
        time.sleep(1.0)
        if self.js("__page.decline()"):
            time.sleep(0.8)

    def picture(self, **more):
        return base64.b64decode(self.do("Page.captureScreenshot", format="png", optimizeForSpeed=True, **more)["data"])

    def close(self):
        self.p.kill()
        self.p.wait()
        shutil.rmtree(self.profile, ignore_errors=True)


def view(w, h):
    """The width a visitor's window would have on a screen of this shape."""
    return 1280 if w > h else 432 if h > w else 900


def address(text):
    url = text.strip()
    if not re.match(r"^[a-z][a-z0-9+.-]*:", url, re.I) or re.match(r"^[\w.-]+:\d+", url):
        url = "https://" + url
    if not re.match(r"^https?://[^/\s]+", url, re.I):
        raise Problem("this is not a web address: " + text)
    return url


def ease(u):
    # Already moving when the clip begins, so the cut has energy, and gently slower at the end.
    return 0.4 * u + 0.6 * (3 * u * u - 2 * u * u * u)


def film(chrome, fps, frames, hold):
    """Sets the page up and returns what brings it to a frame."""
    chrome.js("__page.tidy(%s)" % json.dumps(hold))
    more = None if hold else chrome.js("__page.only()")
    if more is not None:
        time.sleep(0.4)
    top, end, tall = [0, more, chrome.js("innerHeight")] if more is not None else chrome.js("(e => [%s, e.scrollHeight - innerHeight, innerHeight])(__page.scroller())" % ("e.scrollTop" if hold else "__page.opening()"))
    far = 0 if hold else max(0, min(end - top, tall * 0.62 * frames / fps))
    chrome.js("__crimson.hold()")

    def step(i):
        y = "null" if hold else "%.2f" % (top + far * ease(i / max(1, frames - 1)))
        chrome.js("__crimson.step(%.4f, %s)" % (1000 / fps if i else 0, y))
    return step


@contextmanager
def visit(url, w, h, dark):
    chrome = Chrome()
    try:
        chrome.open(url, view(w, h), w, h, dark)
        yield chrome
    finally:
        chrome.close()


def linked(url, w, h, dark):
    """The page itself and up to nine pages of the same site it links to."""
    with visit(url, w, h, dark) as chrome:
        return [url] + chrome.js("""[...new Set([...document.querySelectorAll('a[href]')].map(a => a.href.split('#')[0]))].filter(u => u !== location.href.split('#')[0]
            && u.startsWith(location.origin + '/') && !/privacy|terms|legal|imprint|cookie|log-?in|sign-?(in|up)|contact|cart|\\.\\w{2,4}$/i.test(u)).slice(0, 9)""")


def photograph(url, w, h, dark, folder, starts, wall):
    """A tall picture of a page, well past its first screen, for a scene. `starts` learns where its film begins."""
    with visit(url, w, h, dark) as chrome:
        css = view(w, h)
        chrome.js("__page.tidy(false)")
        # Pages bring things in as you scroll to them.
        for y in (0.5, 1.0, 1.5, 0):
            chrome.js("__page.scroller().scrollTo({ top: %s * innerHeight, behavior: 'instant' })" % y)
            time.sleep(0.25)
        time.sleep(0.4)
        starts[url] = chrome.js("__page.opening() / innerWidth")
        more = None if wall else chrome.js("__page.only()")
        if more is not None:
            starts[url] = 0
            chrome.js("__page.alone.pause && __page.alone.pause()")
            chrome.do("Emulation.setDeviceMetricsOverride", width=css, height=round(h * css / w + more), deviceScaleFactor=w / css, mobile=css < 800)
            time.sleep(0.5)
        # Offers come up when a page has been looked at for a while.
        if not chrome.js("!!__page.alone"):
            chrome.js("__page.tidy(false)")
        tall = min(chrome.js("__page.alone ? innerHeight : Math.max(innerHeight, document.documentElement.scrollHeight)"), 3.2 * h * css / w)
        out = os.path.join(folder, "%d.png" % abs(hash(url)))
        with open(out, "wb") as f:
            f.write(chrome.picture(captureBeyondViewport=True, clip={"x": 0, "y": 0, "width": css, "height": round(tall), "scale": 1}))
        return "file://" + out


def scene(chrome, look, w, h, fps, dark, folder):
    """Opens scene.html on a look and returns what brings it to a frame."""
    pages = [address(p) for p in look.get("pages", [])]
    # On a wall every page is small.
    size = (w // 2, h // 2) if look["look"] == "wall" and min(w, h) >= 1080 else (w, h)
    if look["look"] == "wall" and len(pages) == 1:
        pages = linked(pages[0], *size, dark)
    if pages:
        with ThreadPoolExecutor(4) as pool:
            starts = {}
            look["pictures"] = list(pool.map(lambda u: photograph(u, *size, dark, folder, starts, look["look"] == "wall"), pages))
            look["start"] = starts[pages[0]]
    look.update(width=w, height=h)
    chrome.do("Page.enable")
    chrome.do("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=False)
    chrome.do("Page.addScriptToEvaluateOnNewDocument", source="window.PARAMS = %s;" % json.dumps(look))
    chrome.do("Page.setLifecycleEventsEnabled", enabled=True)
    chrome.events = []
    chrome.do("Page.navigate", url="file://" + os.path.join(os.path.dirname(os.path.abspath(__file__)), "scene.html"))
    chrome.wait_for("load", 20)
    chrome.js("start(%d)" % (6 if pages else 12))
    return lambda i: chrome.js("frame(%.6f, %.6f)" % (i / fps, 1 / fps))


def write(chrome, step, out, w, h, fps, frames, words, band, ground, ffmpeg):
    args = [ffmpeg, "-hide_banner", "-v", "error", "-y", "-f", "image2pipe", "-c:v", "png", "-framerate", str(fps), "-i", "-"]
    args += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
    chain = "[0:v]scale=%d:%d:flags=area[p]" % (w, h - band)
    if words:
        args += ["-i", words]
        # The words come up from under the edge of the picture and are there before anyone looks for them.
        chain += ";[p]pad=%d:%d:0:0:color=0x%s[p];[p][2:v]overlay=0:'H-h+h*exp(-t*12)':format=auto[p]" % (w, h, ground.lstrip("#"))
    args += ["-filter_complex", chain + ";[p]scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setsar=1[v]", "-map", "[v]", "-map", "1:a"]
    args += ["-t", "%.4f" % (frames / fps), "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-g", "15", "-c:a", "aac", "-movflags", "+faststart"]
    args += ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", out]
    enc = subprocess.Popen(args, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for i in range(frames):
            step(i)
            enc.stdin.write(chrome.picture())
        enc.stdin.close()
    except BrokenPipeError:
        pass
    problem = enc.stderr.read().decode().strip()
    if enc.wait():
        raise Problem("ffmpeg could not write the clip: " + problem)


def main(argv):
    def option(name, default=None):
        return argv.pop(argv.index(name) + 1) if name in argv else default
    words, ground, ffmpeg, logo = option("--words"), option("--ground", "#000000"), option("--ffmpeg", "ffmpeg"), option("--logo")
    # A page is read as it looks in the dark, if it can: that is how it will look best on a screen full of video.
    dark, hold = "--dark" in argv or argv[:1] == ["read"], "--hold" in argv
    a = [x for x in argv if not x.startswith("--")]
    if len(a) < 2 or len(a) != {"read": 2, "still": 4, "film": 6, "scene": 6}.get(a[0]):
        raise Problem(__doc__)
    url = "" if a[0] == "scene" else address(a[1])
    w, h = map(int, a[3].split("x")) if len(a) > 3 else (1440, 900)
    band = 0
    if words:
        with open(words, "rb") as f:
            band = struct.unpack(">I", f.read(24)[20:])[0]
    chrome, folder = Chrome(), tempfile.mkdtemp(prefix="crimson-web-")
    try:
        if a[0] == "scene":
            with open(a[1]) as f:
                step = scene(chrome, json.load(f), w, h - band, int(a[4]), dark, folder)
            write(chrome, step, a[2], w, h, int(a[4]), int(a[5]), words, band, ground, ffmpeg)
            return
        chrome.open(url, view(w, h), w, h - band, dark)
        if a[0] == "read":
            before = chrome.picture()
            site = chrome.js("__page.read('%s')" % base64.b64encode(before).decode())
            site["moves"] = chrome.picture() != before
            at = chrome.js("__page.logo()") if logo else None
            if at:
                chrome.do("Emulation.setDefaultBackgroundColorOverride", color={"r": 0, "g": 0, "b": 0, "a": 0})
                at = chrome.js("__page.trim('%s', %s)" % (base64.b64encode(chrome.picture(clip=dict(at, scale=4))).decode(), json.dumps(at)))
            if at:
                # Drawn large: it was made for a corner of the page and goes on a whole screen.
                with open(logo, "wb") as f:
                    f.write(chrome.picture(clip=dict(at, scale=max(1, 1600 / at["width"] / (w / view(w, h))))))
                site["logo"] = logo
            print(json.dumps(site))
        elif a[0] == "still":
            with open(a[2], "wb") as f:
                f.write(chrome.picture())
        else:
            write(chrome, film(chrome, int(a[4]), int(a[5]), hold), a[2], w, h, int(a[4]), int(a[5]), words, band, ground, ffmpeg)
    finally:
        chrome.close()
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Problem as e:
        sys.exit(str(e))
