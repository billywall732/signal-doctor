"""Build data/sources/text/ from the approved allowlist (nothing else is ever fetched).

FCC pages: fcc.gov blocks scripts, so Billy saves them from a browser as data/sources/raw/fcc-<slug>.html
and this script only reads them. OpenWrt wiki pages are downloaded, and saved only if the page
footer shows the expected license. raw/ is gitignored; the cleaned text and LICENSE.md are committed.

    python scripts/fetch_sources.py
"""

import datetime as dt
import re
import sys
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "sources" / "raw"
TEXT = ROOT / "data" / "sources" / "text"
LICENSE_MD = ROOT / "data" / "sources" / "LICENSE.md"
USER_AGENT = "signal-doctor-fetch/0.1"  # honest UA; OpenWrt shows a bot check to browser-like UAs

PD = "Public domain (US federal work, 17 U.S.C. §105)"
CC = "CC BY-SA 4.0"
LICENSE_URLS = {
    CC: "https://creativecommons.org/licenses/by-sa/4.0/",
}
# text that must be in the downloaded page before anything is saved
LICENSE_MARKERS = {CC: "CC Attribution-Share Alike 4.0 International"}
# (tag, id-or-class) of the element that holds the article
CONTAINERS = {"fcc": ("main", None), "openwrt": ("div", "dw-content-page")}

FCC = "https://www.fcc.gov/"
ALLOWLIST = [
    {"name": "fcc-broadband-speed-guide", "title": "Broadband speed guide: internet speed needed for streaming, video calls and games / Velocidad de internet (megas) para videos, videollamadas y juegos",
     "ids": ["fcc:broadband-speed-guide"], "lang": "en",
     "url": FCC + "consumers/guides/broadband-speed-guide", "license": PD},
    {"name": "fcc-guia-de-velocidades-de-banda-ancha", "title": "Guía de velocidades de banda ancha: velocidad de internet (megas) para videos, videollamadas y juegos / Internet speed guide",
     "ids": ["fcc:broadband-speed-guide"], "lang": "es",
     "url": FCC + "consumers/guides/guia-de-velocidades-de-banda-ancha", "license": PD},
    {"name": "fcc-home-network-tips", "title": "Home network tips: Wi-Fi router placement, speed and devices / Consejos para el wifi de la casa: dónde poner el módem o router, velocidad y aparatos",
     "ids": ["fcc:home-network-tips"], "lang": "en",
     "url": FCC + "home-network-tips", "license": PD,
     "drop": [r"^Need Home Internet Service\?[\s\S]*"]},  # low-cost plan referrals, not fixes
    {"name": "fcc-voip-and-911-service", "title": "Wi-Fi calling and internet phone (VoIP) calls to 911 / Llamadas por Wi-Fi e internet (VoIP) al 911 y llamadas de emergencia",
     "ids": ["fcc:wifi-calling"], "lang": "en",
     "url": FCC + "consumers/guides/voip-and-911-service", "license": PD},
    {"name": "fcc-emergency", "title": "Internet and phone outages and emergencies / Cortes de luz y apagones; cortes de internet y teléfono en emergencias",
     "ids": ["fcc:internet-outages", "fcc:wireless-outages"], "lang": "en",
     "url": FCC + "emergency", "license": PD,
     "drop": [r"^Emergency communications tips: Don't be scared, be prepared\.$", r"^ASL [Vv]ideo: .*$"]},  # captions
    # config-heavy wiki pages: keep only the plain-language sections (headings that start with these)
    # and drop (regex, multiline) admin-only lines
    {"name": "openwrt-wifi-channels", "title": "Wi-Fi channels and channel width / Canales del Wi-Fi, ancho de canal e interferencia de los vecinos",
     "ids": ["openwrt:wifi-channels"], "lang": "en",
     "url": "https://openwrt.org/docs/guide-user/network/wifi/basic", "license": CC,
     "keep": ["htmode: Wi-Fi channel width"],
     "drop": [r"^(V?HT\d+[+-]? (Very )?High Throughput|NOHT disables).*$",
              r" Edit htmode options in the file /etc/config/wireless.*$"]},
    {"name": "openwrt-wifi-placement", "title": "Wi-Fi router placement and wired connections / Dónde poner el módem o router y conectar por cable (ethernet)",
     "ids": ["openwrt:wifi-placement"], "lang": "en",
     "url": "https://openwrt.org/docs/guide-user/network/architecture/components", "license": CC,
     "keep": ["Use of physical connections"]},  # the rest is switch/cable shopping and "don't use mesh"
]

SKIP = {"script", "style", "nav", "header", "footer", "aside", "form", "pre", "noscript", "svg", "button", "img"}
SKIP_CLASSES = {"mw-editsection", "toc", "printfooter", "catlinks", "addtoany"}
VOID = {"br", "hr", "img", "meta", "link", "input", "wbr", "source", "area", "col", "base", "embed"}
BLOCKS = {"p", "div", "li", "dt", "dd", "tr", "section", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6"}


class _Text(HTMLParser):
    """Collect the article text as lines; headings become '#' lines, list items '- ', table cells ' | '."""

    def __init__(self, container):
        super().__init__(convert_charrefs=True)
        self.tag, self.marker = container
        self.depth = 0  # >0 while inside the container
        self.skip = []  # stack of tags being skipped
        self.lines, self.buf = [], ""

    def _attrs_match(self, attrs, names):
        values = " ".join(v or "" for k, v in attrs if k in ("id", "class")).split()
        return any(v in names for v in values)

    def handle_starttag(self, tag, attrs):
        if not self.depth:
            if tag == self.tag and (self.marker is None or self._attrs_match(attrs, {self.marker})):
                self.depth = 1
            return
        if tag == self.tag:
            self.depth += 1
        if tag in VOID:
            return
        if self.skip or tag in SKIP or self._attrs_match(attrs, SKIP_CLASSES):
            self.skip.append(tag)
            return
        if tag in BLOCKS:
            self._flush()
        if tag == "li":
            self.buf = "- "
        elif tag in ("td", "th") and self.buf.strip():
            self.buf += " | "

    def handle_endtag(self, tag):
        if not self.depth:
            return
        if self.skip:
            if tag == self.skip[-1]:
                self.skip.pop()
        elif tag in BLOCKS:
            level = int(tag[1]) if tag[0] == "h" and tag[1:].isdigit() else 0
            self._flush("#" * level + " " if level else "")
        if tag == self.tag:
            self.depth -= 1
            if not self.depth:
                self._flush()

    def handle_data(self, data):
        if self.depth and not self.skip:
            self.buf += data

    def _flush(self, prefix=""):
        text = " ".join(self.buf.split())
        if text and text != "-":
            self.lines.append(prefix + text)
        self.buf = ""


def extract(html: str, site: str, keep: list[str] | None = None, drop: list[str] | None = None) -> str:
    """Plain text of the article; with `keep`, only sections whose heading starts with one of those;
    `drop` regexes (multiline) are removed from the result."""
    parser = _Text(CONTAINERS[site])
    parser.feed(html)
    parser.close()
    lines = parser.lines
    if keep:
        kept, level = [], 0  # level of the heading being kept (0 = not keeping)
        for line in lines:
            if line.startswith("#"):
                h = len(line) - len(line.lstrip("#"))
                if level and h <= level:
                    level = 0
                if not level and any(line.lstrip("# ").startswith(k) for k in keep):
                    level = h
            if level:
                kept.append(line)
        lines = kept
    if site == "fcc":
        lines = clean_fcc(lines)
    text = "\n\n".join(lines)
    for pattern in drop or []:
        text = re.sub(pattern, "", text, flags=re.M)
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


# FCC page chrome: language menu, "Related Content" links, and everything from the page footer on
FCC_LANGUAGES = {"English", "Español", "Français", "Kreyòl ayisyen", "Português", "Tagalog", "Tiếng Việt",
                 "한국어", "繁體中文"}
FCC_END = ("Printable Version", "Related Resources", "Date Last Updated", "Bureau/Office:", "Updated:",
           "Request Alternate Format", "Alternate Format Requests", "Solicitudes de formato alternativo")


def clean_fcc(lines: list[str]) -> list[str]:
    out, in_related = [], False
    for line in lines:
        bare = line.lstrip("# ")
        if any(bare.startswith(marker) for marker in FCC_END):
            break  # footer: printable PDF, dates, tags, accessibility and complaint boilerplate
        if line.startswith("- ") and line[2:] in FCC_LANGUAGES:
            continue
        if bare == "Related Content":
            in_related = True
            continue
        if in_related and line.startswith("- "):
            continue
        in_related = False
        out.append(line)
    return out


def header(entry: dict, fetched: str) -> str:
    # Title (EN / ES) is embedded with every passage: helps questions worded differently or in the other language
    return (f"Source: {entry['url']}\nTitle: {entry.get('title', entry['name'])}\nIds: {', '.join(entry['ids'])}\n"
            f"License: {entry['license']}\n"
            f"Lang: {entry['lang']}\nFetched: {fetched}\n\n")


def download(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="replace")


def build(entry: dict) -> tuple[str, str]:
    """Return (text file content, fetch date) or raise ValueError; never saves an unlicensed page."""
    site = entry["name"].split("-")[0]
    raw_path = RAW / f"{entry['name']}.html"
    if site == "fcc":
        raw_path = RAW / f"fcc-{entry['url'].rstrip('/').rsplit('/', 1)[-1]}.html"
        if not raw_path.exists():
            raise ValueError(f"missing {raw_path.relative_to(ROOT)} (save it from the browser)")
        html = raw_path.read_text(encoding="utf-8", errors="replace")
        fetched = dt.date.fromtimestamp(raw_path.stat().st_mtime).isoformat()
    else:
        html = download(entry["url"])
        if LICENSE_MARKERS[entry["license"]] not in html:
            raise ValueError(f"license notice not found on {entry['url']}; not saved")
        RAW.mkdir(parents=True, exist_ok=True)
        raw_path.write_text(html, encoding="utf-8")
        fetched = dt.date.today().isoformat()
    text = extract(html, site, entry.get("keep"), entry.get("drop"))
    if len(text) < 200:
        raise ValueError(f"only {len(text)} characters extracted from {entry['url']}; check the page")
    return header(entry, fetched) + text, fetched


def license_md(rows: list[tuple[dict, str]]) -> str:
    out = [
        "# Source text licenses",
        "",
        "Plain-text extracts used for retrieval. Each file also starts with its source, license and fetch date.",
        "The exact sections kept and lines removed are listed in `scripts/fetch_sources.py`.",
        "",
        "| File | Source | License | Fetched | Changes |",
        "|---|---|---|---|---|",
    ]
    for entry, fetched in rows:
        lic = entry["license"]
        lic = f"[{lic}]({LICENSE_URLS[lic]})" if lic in LICENSE_URLS else lic
        if entry["license"] == CC:
            changes = ("Excerpt, modified: only the listed sections kept, admin/config lines removed, "
                       "converted from HTML to plain text")
        else:
            changes = "Converted to plain text; navigation, page footer and listed lines removed"
        out.append(f"| text/{entry['name']}.txt | {entry['url']} | {lic} | {fetched} | {changes} |")
    out += ["", "OpenWrt wiki excerpts: © OpenWrt wiki contributors, changed as noted above, and shared under",
            "CC BY-SA 4.0 like the originals. FCC pages are US federal works in the public domain.", ""]
    return "\n".join(out)


def main() -> int:
    built, failed = [], []
    for entry in ALLOWLIST:
        try:
            content, fetched = build(entry)
        except (ValueError, OSError) as error:
            failed.append(f"{entry['name']}: {error}")
            continue
        built.append((entry, fetched, content))
        print(f"ok   {entry['name']} ({len(content)} chars)")
    if failed:  # all or nothing, so text/ and LICENSE.md always match
        print("\n".join(f"FAIL {line}" for line in failed) + "\nNothing written.")
        return 1
    TEXT.mkdir(parents=True, exist_ok=True)
    for stale in TEXT.glob("*.txt"):  # pages removed from the allowlist must leave the index too
        stale.unlink()
    for entry, _, content in built:
        (TEXT / f"{entry['name']}.txt").write_text(content, encoding="utf-8")
    LICENSE_MD.write_text(license_md([(e, f) for e, f, _ in built]), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
