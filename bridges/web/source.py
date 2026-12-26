"""Read public page copy for a story without executing the page or loading its assets.

Input is one URL on stdin. The only argument is the system curl chosen by
Crimson. Errors are numeric so a remote response cannot enter app logs.
"""

from html.parser import HTMLParser
import ipaddress
import json
import os
import re
import socket
import subprocess
import sys
import time
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

MAX_PAGE = 1_500_000
MAX_URL = 4096
MAX_TEXT = 12_000
MAX_STYLE = 96_000
# Only editorial pages linked directly by a home page. Don't spider forms,
# query URLs, arbitrary endpoints or third-party links.
SECTIONS = ("about", "about-us", "our-story", "work", "case-studies", "services", "features", "products")
HIDDEN = {"script", "style", "template", "iframe", "noscript", "form", "svg", "canvas",
          "select", "textarea", "video", "audio", "nav", "footer", "dialog", "object"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param",
        "source", "track", "wbr"}


class NotPublic(ValueError):
    pass


class NoText(ValueError):
    pass


def address(url):
    if len(url) > MAX_URL or re.search(r"[\x00-\x20\x7f\\]", url):
        raise NotPublic
    u = urlsplit(url)
    host = (u.hostname or "").encode("idna").decode("ascii").lower()
    if (u.scheme not in ("https", "http") or u.username is not None or ":" in host
            or u.port not in (None, 443 if u.scheme == "https" else 80)
            or len(host) > 253 or not re.fullmatch(r"(?:[a-z0-9-]{1,63}\.)+[a-z][a-z0-9-]{1,62}", host)
            or host.endswith((".localhost", ".local", ".home", ".internal", ".lan", ".arpa", ".onion"))):
        raise NotPublic
    try:
        socket.inet_aton(host)
    except OSError:
        pass
    else:
        raise NotPublic
    path = quote(u.path or "/", safe="/%:@!$&'()*+,;=-._~")
    query = quote(u.query, safe="/?%:@!$&'()*+,;=-._~")
    return urlsplit(urlunsplit((u.scheme, host, path, query, "")))


def resolve(host, port):
    addresses = []
    for _, _, _, _, endpoint in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(endpoint[0])
        # Use the verified address for the actual request, while curl checks
        # TLS against the original host. Don't allow mixed public/private DNS.
        if not ip.is_global or ip.is_multicast or ip.is_reserved or (ip.version == 6 and
                (ip.ipv4_mapped or ip.sixtofour or ip.teredo or "%" in str(ip))):
            raise NotPublic
        literal = str(ip) if ip.version == 4 else "[" + str(ip) + "]"
        if literal not in addresses:
            addresses.append(literal)
    if not addresses:
        raise OSError
    return ",".join(addresses[:6])


def request(curl, u, deadline):
    port = u.port or (443 if u.scheme == "https" else 80)
    pin = resolve(u.hostname, port)
    remaining = int(deadline - time.monotonic())
    if remaining < 1:
        raise TimeoutError
    cmd = [curl, "-q", "--silent", "--globoff", "--proto", "=http,https", "--proxy", "",
           "--connect-timeout", "4", "--max-time", str(min(remaining, 8)),
           "--resolve", f"{u.hostname}:{port}:{pin}", "--max-filesize", str(MAX_PAGE),
           "--header", "Accept: text/html,application/xhtml+xml,text/plain", "--user-agent", "Crimson/1",
           "--write-out", "\n%{http_code}\t%{content_type}\t%{redirect_url}", "--config", "-"]
    env = {"SystemRoot": os.environ["SystemRoot"]} if os.name == "nt" else {}
    with subprocess.Popen(cmd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        # The address can contain a query. Keep it off both process lists.
        proc.stdin.write(("url = " + json.dumps(u.geturl()) + "\n").encode("ascii"))
        proc.stdin.close()
        # Older curl versions only honor max-filesize for Content-Length.
        data = proc.stdout.read(MAX_PAGE + 16384)
        if len(data) >= MAX_PAGE + 16384:
            proc.kill()
            raise ValueError
        if proc.wait():
            raise OSError
    body, _, trailer = data.rpartition(b"\n")
    if len(body) > MAX_PAGE:
        raise ValueError
    code, kind, location = trailer.decode("utf-8").split("\t")
    return int(code), kind.lower(), location, body


def plain(text, limit):
    return " ".join(text.split())[:limit]


# This is deliberately not a CSS renderer. Read literal roles in document
# rules, never infer a palette from colour frequency, logos or other assets.
ROLES = {
    "accent": ("--color-accent", "--accent-color", "--accent", "accent-color"),
    "brand": ("--color-brand", "--brand-color", "--brand"),
    "primary": ("--color-primary", "--primary-color", "--primary"),
    "canvas": ("background-color", "background", "--color-canvas", "--canvas", "--color-background",
               "--background", "--color-bg", "--bg"),
    "ink": ("color", "--color-text-primary", "--text-primary", "--color-text", "--foreground", "--ink"),
}
FAMILY = re.compile(r"[A-Za-z][A-Za-z0-9-]*(?: [A-Za-z0-9-]+){0,3}")
QUOTED = re.compile(r'''/\*.*?(?:\*/|\Z)|"(?:\\.|[^"\\])*(?:"|\Z)|'(?:\\.|[^'\\])*(?:'|\Z)''', re.S)


def resolve_value(value, tokens, dark=False):
    # Follow a short chain of document-level variables, including light-dark()
    # and its paired fallbacks in Lightning CSS output. Cycles yield no data.
    for _ in range(8):
        value = value.strip()
        pair = (re.fullmatch(r"var\(--lightningcss-light\s*,(.+)\)\s*var\(--lightningcss-dark\s*,(.+)\)", value)
                or re.fullmatch(r"light-dark\(([^,]+),(.+)\)", value))
        if pair:
            value = pair.group(2 if dark else 1)
            continue
        ref = re.fullmatch(r"var\(\s*(--[\w-]+)\s*(?:,(.+))?\)", value)
        if not ref:
            return value
        value = tokens.get(ref.group(1), ref.group(2) or "")
    return ""


def color(value):
    if re.fullmatch("#[0-9a-fA-F]{3}", value):
        return "#" + "".join(c * 2 for c in value[1:]).lower()
    if re.fullmatch("#[0-9a-fA-F]{6}", value):
        return value.lower()
    return ""


def identity(styles, theme):
    tokens, local = {}, []
    for css in styles:
        # A comment, font URL or quoted content cannot introduce more rules.
        css = QUOTED.sub(lambda m: m[0][1:-1] if FAMILY.fullmatch(m[0][1:-1]) else " ", css)
        fragments = re.split(r"([{}])", css)
        selectors = []
        for body, mark in zip(fragments[::2], fragments[1::2]):
            if mark == "{":
                selectors.append(body.rsplit(";", 1)[-1].strip())
                continue
            if not selectors:
                continue
            selector = selectors.pop()
            if len(selectors) > 4 or not all(s.startswith("@layer ") for s in selectors):
                continue
            root = any(s.strip() in {":root", "html", "body"} for s in selector.split(","))
            for decl in body.split(";"):
                key, sep, value = decl.partition(":")
                key, value = key.strip(), value.strip()
                if not sep or len(key) > 64 or len(value) > 192:
                    continue
                if root and len(tokens) < 512:
                    tokens[key] = value
                elif not root and key in ROLES["accent"] and len(local) < 12:
                    local.append(value)

    # Report only resolved, typed values with fixed labels. Neither raw CSS,
    # selectors nor page-defined variable names enter a writing request.
    signals, night = {}, {}
    for role, names in ROLES.items():
        for name in names:
            if name not in tokens:
                continue
            day = color(resolve_value(tokens[name], tokens))
            if day:
                signals[role] = day
                dark = color(resolve_value(tokens[name], tokens, True))
                if dark and dark != day:
                    night[role] = dark
                break
    accents = list(dict.fromkeys(signals[k] for k in ("accent", "brand", "primary") if k in signals))
    fields = {"colors": accents}
    for key, source in (("ink", "ink"), ("background", "canvas")):
        if source in signals:
            fields[key] = signals[source]
    if night:
        signals["dark"] = night
    scoped = []
    for value in local:
        tone = color(resolve_value(value, tokens))
        if tone and tone not in accents + scoped:
            scoped.append(tone)
    if scoped:
        signals["section_accents"] = scoped[:3]
    for name in ("--font-display", "--font-heading", "--font-family-display"):
        family = resolve_value(tokens.get(name, ""), tokens).split(",", 1)[0].strip()
        if 1 < len(family) <= 48 and FAMILY.fullmatch(family) and family.lower() not in {
                "sans-serif", "serif", "system-ui", "inherit", "initial", "unset", "monospace"}:
            fields["font"] = signals["display_family"] = family
            break
    if color(theme):
        signals["browser_theme"] = color(theme)
    if signals:
        fields["identity"] = signals
    return fields


class Copy(HTMLParser):
    """Keep type and prose, suppress markup, assets and hidden content."""

    def __init__(self):
        super().__init__()
        self.skip = []
        self.title = []
        self.words = []
        self.links = []
        self.meta = {}
        self.styles = []
        self.budget = MAX_STYLE
        self.in_style = False
        self.in_title = False
        self.in_head = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a" and a.get("href") and len(self.links) < 128 and (not self.skip or self.skip[-1] in {"nav", "footer"}):
            self.links.append(a["href"])
        if self.skip:
            if tag == self.skip[-1] and tag not in VOID:
                self.skip.append(tag)
            return
        if tag == "head":
            self.in_head = True
        if tag == "body":
            self.in_head = False
        if tag == "style" and not a.get("media") and a.get("type", "text/css") == "text/css":
            self.in_style = True
        if tag == "meta" and a.get("content"):
            name = (a.get("property") or a.get("name") or "").lower()
            if name in {"og:title", "og:site_name", "description", "og:description", "theme-color"}:
                self.meta.setdefault(name, plain(a["content"], 600))
        if tag in VOID:
            return
        if (tag in HIDDEN or "hidden" in a or (a.get("aria-hidden") or "").lower() == "true"
                or re.search(r"(display\s*:\s*none|visibility\s*:\s*hidden)", a.get("style") or "", re.I)):
            self.skip.append(tag)
        elif tag == "title":
            self.in_title = True

    def handle_endtag(self, tag):
        if tag == "style":
            self.in_style = False
        if self.skip:
            if tag == self.skip[-1]:
                self.skip.pop()
        elif tag == "title":
            self.in_title = False
        elif tag == "head":
            self.in_head = False

    def handle_data(self, text):
        if self.in_style and self.budget:
            self.styles.append(text[:self.budget])
            self.budget -= len(self.styles[-1])
        if self.skip or not text.strip():
            return
        if self.in_title:
            self.title.append(text)
        elif not self.in_head:
            self.words.append(text)

    def site(self):
        cues = identity(self.styles, self.meta.get("theme-color", ""))
        # Keep the writer's input budget stable, including the new role notes.
        allowance = MAX_TEXT - (700 + len(json.dumps(cues)) if "identity" in cues else 0)
        return dict(title=plain(" ".join(self.title) or self.meta.get("og:title", ""), 240),
                    name=plain(self.meta.get("og:site_name", ""), 100),
                    description=self.meta.get("description") or self.meta.get("og:description", ""),
                    text=plain(" ".join(self.words), allowance),
                    **cues)


def read(curl, u, deadline):
    for _ in range(4):
        code, kind, location, data = request(curl, u, deadline)
        if code in (301, 302, 303, 307, 308) and location:
            target = address(urljoin(u.geturl(), location))
            if (target.hostname.removeprefix("www.") != u.hostname.removeprefix("www.")
                    or (u.scheme == "https" and target.scheme != "https")):
                raise NotPublic
            u = target
            continue
        if code != 200:
            raise OSError
        mime = kind.split(";")[0].strip()
        if mime not in {"text/html", "application/xhtml+xml", "text/plain"} or b"\x00" in data:
            raise NoText
        encoding = "cp1252" if "windows-1252" in kind or "iso-8859-1" in kind else "utf-8"
        text = data.decode(encoding, errors="replace")
        page = Copy()
        if mime == "text/plain":
            page.handle_data(text)
        else:
            page.feed(text)
            page.close()
        return u, page
    raise NotPublic


def research(curl, url):
    deadline = time.monotonic() + 15
    u, page = read(curl, address(url), deadline)
    site = page.site()
    if u.path == "/" and not u.query:
        candidates = {}
        for href in page.links:
            try:
                link = address(urljoin(u.geturl(), href))
            except ValueError:
                continue
            slug = link.path.strip("/")
            if link.netloc == u.netloc and link.scheme == u.scheme and not link.query and slug in SECTIONS:
                candidates.setdefault(slug, link)
        for slug in sorted(candidates, key=SECTIONS.index)[:2]:
            if time.monotonic() >= deadline - 1:
                break
            try:
                final, subpage = read(curl, candidates[slug], deadline)
            except (ValueError, OSError):
                continue
            sub = subpage.site()
            if final.path != u.path and sub["text"] and sub["text"] not in site["text"]:
                site.setdefault("links", []).append(dict(heading=sub["title"], about=plain(sub["text"], 1600)))
    if len(site["text"] + site["description"]) < 32 and not site.get("links"):
        raise NoText
    return site


if __name__ == "__main__":
    try:
        print(json.dumps(research(sys.argv[1], sys.stdin.buffer.read(MAX_URL + 1).decode("utf-8"))))
    except NotPublic:
        sys.exit(2)
    except NoText:
        sys.exit(3)
    except (ValueError, OSError, AssertionError):
        sys.exit(1)
