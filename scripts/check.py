#!/usr/bin/env python3
"""Check the page before it goes out. It reads what is on disk and never writes.

    python3 scripts/check.py

Ten rules: fresh, safe, still, honest, fits, readable, picture, hundred, counted, light. Standard library only.
"""
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True
import build_cards as build  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SVG = "{http://www.w3.org/2000/svg}"
SAFE = {SVG + name for name in ("svg title style defs g path rect text filter feGaussianBlur linearGradient radialGradient stop "
                                "clipPath pattern").split()}
PAGE_TAGS = {"p", "a", "picture", "source", "img", "details", "summary"}
UNWANTED = re.compile("[\u2013\u2014]|\\b(?:streak|followers|stars|\\d+ commits)\\b", re.I)  # no dashes, and no counts that are old tomorrow
problems = []


def rule(name, good, message):
    if not good:
        problems.append(f"{name}: {message}")


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (list, dict)):
        for item in value.values() if isinstance(value, dict) else value:
            yield from strings(item)


def luminance(color):
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return sum(share * (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4) for share, v in zip((.2126, .7152, .0722), parts))


def contrast(one, other):
    high, low = sorted((luminance(one), luminance(other)), reverse=True)
    return (high + .05) / (low + .05)


def squares(root):
    """Lit squares in a card, counted from the drawing itself: one M for each."""
    return sum(e.get("d").count("M") for e in root.iter(SVG + "path") if e.get("stroke-linejoin") and e.get("class") == "in")


def visitor(name):
    """Who gets this file: everyone loads the cards of one theme in one size."""
    return ("small " if "-small-" in name else "") + name.rsplit("-", 1)[1].removesuffix(".svg")


class Page(HTMLParser):
    """Every picture on the page with the link around it."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags, self.pictures, self.href = set(), [], None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.add(tag)
        if tag == "a":
            self.href = attrs.get("href")
        elif tag == "picture":
            self.pictures.append({"href": self.href, "sources": [], "img": {}})
        elif tag == "source":
            self.pictures[-1]["sources"].append(attrs)
        elif tag == "img":
            self.pictures[-1]["img"] = attrs

    def handle_endtag(self, tag):
        self.href = None if tag == "a" else self.href


def check_card(name, svg, known):
    root = ET.fromstring(svg)
    width, height = (float(v) for v in root.get("viewBox").split()[2:])

    # safe: shapes and words only, nothing fetched, nothing that runs
    strange = {e.tag for e in root.iter()} - SAFE
    rule("safe", not strange, f"{name} holds {sorted(strange)}")
    handlers = [key for e in root.iter() for key in e.attrib if key.lower().startswith("on") or "href" in key.lower()]
    rule("safe", not handlers, f"{name} has {handlers}")
    rest = svg.replace('xmlns="http://www.w3.org/2000/svg"', "", 1)
    rule("safe", not re.search(r"https?:|@import|data:|url\((?!#)", rest), f"{name} points outside itself")
    rule("safe", root.get("role") == "img" and root[0].tag == SVG + "title" and bool(root[0].text), f"{name} has no name to read out")

    # still: it builds once, in under five seconds, and holds; and it does not build at all for whoever asked for less motion
    style = root.find(SVG + "style").text
    moves = re.findall(r"animation:([^;}]*)", style)  # each one: a name, how long, how it eases, "both", and nothing about repeating
    once = [m for move in moves if (m := re.fullmatch(r"\w+ ([\d.]+)s (?:linear|ease|ease-in|ease-out|ease-in-out) both", move))]
    rule("still", len(once) + moves.count("none!important") == len(moves) and "iteration" not in svg
         and svg.count("animation") == style.count("animation"), f"{name} may repeat a move: {moves}")
    longest = max((float(m.group(1)) for m in once), default=0)
    waits = [float(m.group(1)) for e in root.iter() if (m := re.search(r"--d:([\d.]+)s", e.get("style", "")))]
    rule("still", max(waits, default=0) + longest < 5, f"{name} still moves after five seconds")
    rule("still", "(prefers-reduced-motion:reduce){*{animation:none!important}}" in style, f"{name} ignores reduced motion")

    # honest and fits: every word comes from profile.json, inside the card, on no other word
    lines = []
    for e in root.iter(SVG + "text"):
        value, x, y, size = e.text or "", float(e.get("x")), float(e.get("y")), float(e.get("font-size"))
        rule("readable", size in build.SIZES, f"{name}: {value!r} is set in {size:g}, the page has five sizes: {build.SIZES}")
        rule("honest", value and any(f" {value} " in f" {text} " for text in known), f"{name} says {value!r}, profile.json does not")
        span = len(value) * size * build.ROOM
        start = x - {"end": span, "middle": span / 2}.get(e.get("text-anchor"), 0)
        rule("fits", start >= build.EDGE - 1 and start + span <= width - build.EDGE + 1 and size * .8 <= y <= height - 2,
             f"{name}: {value!r} leaves the card")
        lines.append((y, start, start + len(value) * size * build.LETTER, size, value))
    for i, (y, start, end, size, value) in enumerate(lines):
        for other in lines[i + 1:]:
            apart = abs(y - other[0]) >= min(size, other[3]) * .9 or end <= other[1] or other[2] <= start
            rule("fits", apart, f"{name}: {value!r} runs into {other[4]!r}")
    return root


def preserved(cards, name):
    return all(root.get("preserveAspectRatio") == "none" for key, root in cards.items() if key.startswith(name + "-"))


def check_page(d, page, cards):
    parser = Page()
    parser.feed(page)
    rule("picture", parser.tags <= PAGE_TAGS, f"README.md has {sorted(parser.tags - PAGE_TAGS)}")
    order = [(name, url) for name, _, url, _ in sum(build.cards(d), [])]
    rule("picture", len(parser.pictures) == len(order), f"README.md shows {len(parser.pictures)} cards of {len(order)}")
    for (name, url), shown in zip(order, parser.pictures):
        media = [source.get("media", "") for source in shown["sources"]]
        files = [source.get("srcset") for source in shown["sources"]] + [shown["img"].get("src")]
        want = [f"assets/{name}-{kind}.svg" for kind in ("small-dark", "small-light", "dark", "light")]
        rule("picture", files == want, f"{name}: wrong files {files}")
        # With a space after the colon GitHub drops the screen width from the small cards, and a computer gets a phone's card.
        rule("picture", len(media) == 3 and "max-width" in media[0] and "(prefers-color-scheme:dark)" in media[0]
             and "scheme: " not in media[0] and "max-width" in media[1] and "scheme" not in media[1]
             and media[2] == "(prefers-color-scheme: dark)", f"{name}: wrong media {media}")
        alt = shown["img"].get("alt", "")
        rule("picture", len(alt) > 2 and alt in (cards[f"{name}-light.svg"][0].text, *strings(d)), f"{name}: its alt text is not what the card says")
        share = float(cards[f"{name}-light.svg"].get("width")) / build.WIDE * 100
        rule("picture", abs(float(shown["img"].get("width", "0%")[:-1]) - share) < .1 and [source.get("width") for source in shown["sources"]] == ["100%", "100%", None],
             f"{name}: drawn for {share:.4g}% of the page, shown at {shown['img'].get('width')}")
        rule("picture", preserved(cards, name), f"{name}: its edges move when the browser rounds its height")
        rule("picture", shown["href"] == url and url.startswith("https://"), f"{name}: leads to {shown['href']}")
        if name.startswith("project-"):
            rule("picture", re.fullmatch(r"https://github\.com/[\w-]+/" + re.escape(name[8:]), url), f"{name}: {url} is not its repository")
    text = page.split("<details>")[-1]
    said = [row["text"] for row in d["log"]] + [v for p in d["projects"] for v in (p["text"], f"({build.repo(d, p)})", *p.get("tags", []), p.get("command", ""))]
    said += [f'({item["url"]})' for item in d["start"] + d["links"]] + [d["tagline"], d["open_to"], d["where"], ", ".join(d["stack"]), d["languages"]["note"]]
    said += [f"{name} {share}" for name, share, _ in build.shares(d["languages"]["bytes"])]
    missing = [value for value in said if value not in text]
    rule("honest", not missing, f"the plain text leaves out {missing}")
    for target in re.findall(r"\]\((?!https://)([^)]*)\)", text):
        rule("picture", (ROOT / target).is_file(), f"README.md links {target}, which is not there")


def main():
    d = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
    drawn = build.draw_all(d)
    there = {path.name for path in (ROOT / "assets").iterdir() if not path.name.startswith(".")}
    disk = {name: (ROOT / "assets" / name).read_text(encoding="utf-8") for name in drawn if name in there}
    page = (ROOT / "README.md").read_text(encoding="utf-8")
    old = sorted(name for name in drawn if disk.get(name) != drawn[name])
    rule("fresh", not old and page == build.readme(d), f"run scripts/build_cards.py, these are not its work: {old or 'README.md'}")
    rule("fresh", there <= drawn.keys(), f"no card on the page uses {sorted(there - drawn.keys())}: take them out of assets/")

    shares = build.shares(d["languages"]["bytes"])
    counted, loads = {}, {}
    known = [*strings(d), "$", *(part for name, share, _ in shares for part in (name, share))]
    footers = {name: re.search(r"\(([\d,]+)/\1\)", svg) for name, svg in disk.items() if name.startswith("footer")}
    known += [d["footer"][1].replace("{n}", found.group(1)) for found in footers.values() if found]
    cards = {name: check_card(name, svg, known) for name, svg in sorted(disk.items())}
    for name, root in cards.items():
        counted[visitor(name)] = counted.get(visitor(name), 0) + squares(root)
        loads[visitor(name)] = loads.get(visitor(name), 0) + len(disk[name].encode())
        rule("light", len(disk[name].encode()) < 60_000, f"{name} is {len(disk[name].encode()) // 1000} KB")
        if name.startswith("languages"):
            rule("hundred", squares(root) == 1 + 100 + len(shares), f"{name} has {squares(root)} squares: not one for the head, a hundred and a legend")
    rule("hundred", sum(count for _, _, count in shares) == 100 and abs(sum(float(s[:-1]) for _, s, _ in shares) - 100) < .11,
         f"the languages add up to {shares}")
    for name, found in footers.items():
        there = counted[visitor(name)]
        rule("counted", found and int(found.group(1).replace(",", "")) == there, f"{name} claims {found and found.group(1)}, there are {there}")
    for who, load in loads.items():
        rule("light", load < 150_000, f"a visitor loads {load // 1000} KB ({who})")

    if not old:
        check_page(d, page, cards)
    for text in (page, *strings(d), *disk.values()):
        found = UNWANTED.search(text)
        rule("honest", not found, f"{found and found.group(0)!r} in {text[:60]!r}")
    for look, themes in build.PALETTES.items():
        for theme, c in themes.items():
            pairs = [(word, ground) for word in ("ink", "soft") for ground in ("page", "face", "well")]
            for word, ground in pairs + [("key_ink", "key"), ("key_soft", "key")]:
                ratio = contrast(c[word], c[ground])
                rule("readable", ratio >= 4.5, f"{look} {theme}: {word} on {ground} is {ratio:.1f} to 1")

    for problem in problems:
        print("FAIL", problem)
    print(f"{len(disk)} cards, " + (f"{len(problems)} problems" if problems else "all ten rules hold"))
    return bool(problems)


if __name__ == "__main__":
    raise SystemExit(main())
