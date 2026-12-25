#!/usr/bin/env python3
"""Draw this profile page: every card is an SVG made of squares, every word comes from profile.json.

    python3 scripts/build_cards.py                      write assets/ and README.md
    python3 scripts/build_cards.py --look red --out DIR  draw another palette into another folder

Each card is drawn four times: dark and light, wide and small. The small one is set for a phone, not shrunk to it.
Nothing loops: a card builds itself once, in under five seconds, and then holds still.
Standard library only. The same input always gives the same bytes.
"""
import argparse
import html
import json
from pathlib import Path
import random
import textwrap

ROOT = Path(__file__).resolve().parents[1]
FONT = "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,'Liberation Mono',monospace"
LETTER = .602          # width of one letter in these fonts, as a share of its size
ROOM = .62             # and the width set aside for it, so that no reader's font can push a word over an edge
WIDE, SMALL = 680, 320  # drawing widths: a computer's column and a phone's
EDGE = 6               # every left and right edge on the page lines up here
SIZES = ROLE, HEAD, LINE, BODY, NOTE = 19, 16, 14, 13, 12  # the only five sizes of type

# ink and soft are for words; lit, hot and dim for squares; face, rim and deep for parts that stand up; well for parts
# that are set in; key is the one part in the strongest colour, the link to press first; shares are the three languages.
PALETTES = {
    "bone": {
        "dark": dict(page="#0d1117", ink="#f0ede4", soft="#a8a498", lit="#ddd8ca", hot="#ffffff", dim="#a19c8e", glow=.3,
                     face="#24262a", rim="#565a61", deep=.85, well="#07080a", edge=.2, carve=.9,
                     key="#efebe0", key_ink="#121212", key_soft="#4d4a42",
                     shares=("#ddd8ca", "#8f8a7d", "#57544c"), gleam=0.5),
        "light": dict(page="#ffffff", ink="#1b1a17", soft="#5b584f", lit="#24231f", hot="#5d594f", dim="#0c0b0a", glow=.1,
                      face="#f4f1e8", rim="#d3cec0", deep=.3, well="#efece3", edge=.95, carve=.3,
                      key="#1d1c19", key_ink="#f3efe4", key_soft="#b9b4a6",
                      shares=("#24231f", "#8d8879", "#bdb8aa"), gleam=0.085),
    },
    "red": {
        "dark": dict(page="#0d1117", ink="#f0f6fc", soft="#9198a1", lit="#e3202b", hot="#ff7a73", dim="#a5121c", glow=.5,
                     face="#22262d", rim="#535963", deep=.85, well="#07080a", edge=.2, carve=.9,
                     key="#c9141d", key_ink="#ffffff", key_soft="#ffe1df",
                     shares=("#e3202b", "#ece7de", "#6d565a"), gleam=.085),
        "light": dict(page="#ffffff", ink="#1f2328", soft="#59636e", lit="#d1161f", hot="#f4645f", dim="#9d0f18", glow=.14,
                      face="#f6f8fa", rim="#d1d9e0", deep=.28, well="#eef1f4", edge=.95, carve=.3,
                      key="#c9141d", key_ink="#ffffff", key_soft="#ffe1df",
                      shares=("#d1161f", "#3b4048", "#c2b0b2"), gleam=.085),
    },
}
GLYPHS = {
    "J": "00111 00010 00010 00010 10010 10010 01100", "O": "01110 10001 10001 10001 10001 10001 01110",
    "R": "11110 10001 10001 11110 10100 10010 10001", "D": "11110 10001 10001 10001 10001 10001 11110",
    "A": "01110 10001 10001 11111 10001 10001 10001", "N": "10001 11001 11001 10101 10011 10011 10001",
    "T": "11111 00100 00100 00100 00100 00100 00100", "U": "10001 10001 10001 10001 10001 10001 01110",
    "G": "01110 10001 10000 10111 10001 10001 01110",
}
LETTERS_WIDE, LETTERS_TALL = 70, 32  # both lines of the name, in squares
CHROMA = ("111 100 100 100 111", "101 101 111 101 101")  # ChromaDB has no icon in the set, so it gets its two letters
STYLE = (
    ".in{animation:in .45s ease-out both;animation-delay:var(--d,0s)}@keyframes in{from{opacity:0}}"
    ".by{animation:by .5s ease-in-out both;animation-delay:var(--d,0s)}@keyframes by{45%{opacity:var(--o)}}"
    "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
)


def esc(value):
    return html.escape(str(value), quote=True)


def num(value, digits=2):
    return f"{value:.{digits}f}".rstrip("0").rstrip(".") if isinstance(value, float) else str(value)


def tag(name, body=None, **attributes):
    """tag("rect", x=1, stroke_width=2) -> <rect x="1" stroke-width="2"/>. None leaves an attribute out."""
    pairs = "".join(f' {key.rstrip("_").replace("_", "-")}="{esc(num(value))}"'
                    for key, value in attributes.items() if value is not None)
    return f"<{name}{pairs}/>" if body is None else f"<{name}{pairs}>{body}</{name}>"


def length(text, size):
    return len(text) * size * LETTER


def wrap(text, room, size):
    return textwrap.wrap(text, int(room / (size * ROOM)), break_long_words=False, break_on_hyphens=False)


class Card:
    """One SVG. It keeps count of the squares it lights."""

    def __init__(self, width, height, title, colors, small):
        self.width, self.height, self.title, self.c = width, height, title, colors
        self.alt = title  # what the README says for this picture; the title is what the file says when it is opened alone
        self.right, self.parts, self.defs, self.count = width - EDGE, [], [], 0
        if small:  # its own ground keeps a small card readable when the phone and GitHub are set to different themes
            self.add("rect", width=width, height=height, rx=8, fill=colors["page"])

    def add(self, name, body=None, **attributes):
        self.parts.append(tag(name, body, **attributes))

    def define(self, name, body, **attributes):
        """Keep a filter, gradient or clip for later and return the reference to it."""
        key = f"d{len(self.defs)}"
        self.defs.append(tag(name, body, id=key, **attributes))
        return f"url(#{key})"

    def text(self, x, y, value, size=LINE, color=None, bold=False, delay=0.0, anchor=None, limit=None):
        """Words. A word that would be cut stops the build."""
        span = len(value) * size * ROOM
        start = x - span if anchor == "end" else x - span / 2 if anchor == "middle" else x
        if start < EDGE - 1 or start + span > (limit or self.right) + 1:
            raise SystemExit(f"{self.title[:30]!r} ({self.width} wide): no room for {value!r}")
        self.add("text", esc(value), x=x, y=y, font_size=size, text_anchor=anchor, font_weight=700 if bold else None,
                 fill=color or self.c["ink"], class_="in", style=f"--d:{num(delay)}s")

    def squares(self, spots, pitch, color, delay=0.0, opacity=None, share=.8, passing=None):
        """Many squares as one path; the stroke rounds their corners. A passing square lights up once and goes out."""
        side = pitch * share
        round_, inner = side * .36, num(side * .64, 1)
        path = "".join(f"M{num(x + round_ / 2, 1)} {num(y + round_ / 2, 1)}h{inner}v{inner}h-{inner}z" for x, y in spots)
        self.count += 0 if passing else len(spots)
        self.add("path", d=path, fill=color, stroke=color, stroke_width=round_, stroke_linejoin="round", opacity=0 if passing else opacity,
                 class_="by" if passing else "in", style=f"--d:{num(delay)}s" + (f";--o:{passing}" if passing else ""))

    def bullet(self, x, y, size=9.0, delay=0.0, color=None, opacity=None):
        self.squares([(x, y)], size, color or self.c["lit"], delay, opacity, share=1)

    def rule(self, y):
        self.add("path", d=f"M{EDGE} {num(y)}H{num(self.right)}", stroke=self.c["ink"], stroke_opacity=.13)

    def blur(self, amount):
        return self.define("filter", tag("feGaussianBlur", stdDeviation=amount), x="-30%", y="-50%", width="160%", height="220%")

    def board(self, x, y, width, height, radius=12):
        """A part that is set into the page: shade falls in from the upper left, the far edge catches the light."""
        box = dict(x=x, y=y, width=width, height=height, rx=radius)
        inside = self.define("clipPath", tag("rect", **box))
        light = self.define("linearGradient", tag("stop", offset=.45, stop_color="#fff", stop_opacity=0)
                            + tag("stop", offset=1, stop_color="#fff", stop_opacity=self.c["edge"]), x2=1, y2=1)
        shade = tag("rect", x=x - 14, y=y - 14, width=width + 28, height=height + 28, rx=radius + 14, fill="none",
                    stroke="#000", stroke_opacity=self.c["carve"], stroke_width=28, transform="translate(3 6)",
                    filter=self.blur(min(9.0, height * .14)))
        self.add("rect", **box, fill=self.c["well"])
        self.add("g", shade, clip_path=inside)
        self.add("rect", **box, fill="none", stroke=self.c["rim"], stroke_opacity=.55)
        self.add("rect", **box, fill="none", stroke=light, stroke_width=1.5)

    def key(self, height, light=False, radius=12):
        """A part that stands up. The light comes from the upper left, so its shade falls down and to the right."""
        c, dark = self.c, (self.c["page"] == "#0d1117") != (light and self.c["gleam"] > .1)
        x, y, width = EDGE, 2, self.width - 2 * EDGE
        box = dict(x=x, y=y, width=width, height=height, rx=radius)
        for grow, right, down, blur, share in ((-2, 2, 6, 3.6, 1), (0, .7, 1.6, 1.2, .8)):
            self.add("rect", x=x - grow, y=y - grow, width=width + 2 * grow, height=height + 2 * grow, rx=radius,
                     opacity=c["deep"] * share, transform=f"translate({right} {down})", filter=self.blur(blur))
        gleam = self.define("radialGradient", tag("stop", stop_color="#fff", stop_opacity=c["gleam"] if light else .085 if dark else .5)
                            + tag("stop", offset=.7, stop_color="#fff", stop_opacity=0), cx=.12, cy=0, r=1.1)
        bevel = self.define("linearGradient", tag("stop", stop_color="#fff", stop_opacity=.34 if dark else 1)
                            + tag("stop", offset=.5, stop_color="#fff", stop_opacity=0)
                            + tag("stop", offset=1, stop_color="#000", stop_opacity=.5 if dark else .16), x2=.55, y2=1)
        self.add("rect", **box, fill=c["key"] if light else c["face"])
        self.add("rect", **box, fill=gleam)
        if not light:
            self.add("rect", x=x + .5, y=y + .5, width=width - 1, height=height - 1, rx=radius - .5, fill="none", stroke=c["rim"])
        self.add("rect", x=x + 1, y=y + 1, width=width - 2, height=height - 2, rx=radius - 1, fill="none", stroke=bevel,
                 stroke_width=1.2)

    def head(self, label, command):
        self.bullet(EDGE, 21, 10)
        self.text(EDGE + 22, 32, label, HEAD, bold=True)
        self.text(EDGE + 36 + length(label, HEAD), 32, command, NOTE if self.width < WIDE else BODY, self.c["soft"])
        self.rule(45)

    def svg(self):
        body = (tag("title", esc(self.title), id="t") + f"<style>{STYLE}</style>" + tag("defs", "".join(self.defs))
                + tag("g", "".join(self.parts), font_family=FONT))
        return tag("svg", body, xmlns="http://www.w3.org/2000/svg", viewBox=f"0 0 {num(self.width)} {num(self.height)}",
                   width=self.width, height=self.height, preserveAspectRatio="none",  # a browser rounds the height to a whole
                   role="img", aria_labelledby="t") + "\n"                             # pixel; without this the card shrinks by it


def spread(per):
    """The step that puts `per` squares from edge to edge of a card, the last one flush."""
    return lambda width, share=.8: (width - 2 * EDGE) / (per - 1 + share)


# ---- the cards ----

def name_in_squares(card, words, x, y, columns, rows, pitch):
    """Loose squares light up once, from left to right, and the letters stay where they passed."""
    c, rng, letters = card.c, random.Random("JORDAN TRUONG"), {}
    left, top = (columns - LETTERS_WIDE) // 2, (rows - LETTERS_TALL) // 2
    for line, word in enumerate(words):
        for place, letter in enumerate(word):
            for row, bits in enumerate(GLYPHS[letter].split()):
                for column, bit in enumerate(bits):
                    for corner in range(4 if bit == "1" else 0):  # each point of a letter is two squares by two
                        depth = row * 2 + corner // 2
                        letters[left + place * 12 + column * 2 + corner % 2, top + line * 18 + depth] = depth

    def at(cells):
        return [(x + column * pitch, y + row * pitch) for column, row in cells]

    unlit = tag("rect", width=pitch * .8, height=pitch * .8, rx=pitch * .18, fill=c["ink"], opacity=.06)
    grid = card.define("pattern", unlit, x=x, y=y, width=pitch, height=pitch, patternUnits="userSpaceOnUse")
    card.add("rect", x=x, y=y, width=columns * pitch, height=rows * pitch, fill=grid)
    glow = "".join(f"M{num(px)} {num(py)}h{num(pitch)}v{num(pitch)}h-{num(pitch)}z" for px, py in at(sorted(letters)))
    card.add("path", d=glow, fill=c["lit"], opacity=c["glow"], filter=card.blur(pitch * 1.15), class_="in", style="--d:1.5s")

    loose, lit = {}, {}
    for column in range(1, columns - 1):
        for row in range(1, rows - 1):
            if (column, row) not in letters and rng.random() < .3:
                wave = min(11, int(column / columns * 9 + rng.random() * 3))
                loose.setdefault((wave, rng.randrange(3)), []).append((column, row))
    for (column, row), depth in sorted(letters.items()):  # lit from above: bright at the top of a letter, dim at its foot
        roll, wave = rng.random(), min(13, int(column / columns * 11 + rng.random() * 3))
        shade = "hot" if roll < (.4 if depth < 4 else .04) else "dim" if roll > (.56 if depth >= 10 else .97) else "lit"
        lit.setdefault((wave, shade), []).append((column, row))
    for (wave, shade), cells in sorted(loose.items()):
        card.squares(at(cells), pitch, c[("lit", "dim", "hot")[shade]], wave * .11, passing=(.62, .5, .42)[shade])
    for (wave, shade), cells in sorted(lit.items()):
        card.squares(at(cells), pitch, c[shade], .25 + wave * .11)


def hero(d, colors, small):
    title = f'{d["name"]}. {d["role"]}. {d["tagline"]} {d["open_to"]}. {d["where"]}. {d["plain"]["hint"]}'
    words, facts = d["pixel_name"].split(), (d["open_to"], d["where"])
    if len(words) != 2 or max(map(len, words)) > 6 or not GLYPHS.keys() >= set("".join(words)):
        raise SystemExit(f'profile.json: "pixel_name" is two words of up to six letters, and these are drawn: {"".join(GLYPHS)}')
    if small:
        role = [line for part in d["role"].replace(" and ", "\nand ").splitlines() for line in wrap(part, 306, ROLE)]
        lines, facts, y = wrap(d["tagline"], 300, LINE), [wrap(fact, 286, BODY) for fact in facts], 158 + 24 * len(role)
        card = Card(SMALL, y + 28 + 20 * len(lines) + 19 * sum(map(len, facts)), title, colors, small)
        card.board(EDGE, 2, SMALL - 2 * EDGE, 148)
        name_in_squares(card, words, 12, 8, 74, 34, 4)
        for i, line in enumerate(role):
            card.text(EDGE, 180 + i * 24, line, ROLE, bold=True, delay=.1)
        for i, line in enumerate(lines):
            card.text(EDGE, y + 25 + i * 20, line, LINE, colors["soft"], delay=.2)
        y += 31 + 20 * len(lines)
        for fact in facts:
            card.bullet(EDGE, y - 9, delay=.3)
            for line in fact:
                card.text(EDGE + 18, y, line, BODY, delay=.3)
                y += 19
        return card
    card = Card(WIDE, 424, title, colors, small)
    card.board(EDGE, 2, WIDE - 2 * EDGE, 304)
    name_in_squares(card, words, 20, 11, 80, 36, 8)
    card.text(EDGE, 339, d["role"], ROLE, bold=True, delay=.1)
    card.text(EDGE, 363, d["tagline"], BODY, colors["soft"], delay=.2)
    for y, fact in zip((392, 414), facts):
        card.bullet(EDGE, y - 10, delay=.3)
        card.text(EDGE + 19, y, fact, BODY, delay=.3)
    return card


def about(d, colors, small):
    """git log --graph: his own work is the trunk, the call center is the branch."""
    label, command, alt = d["heads"]["about"]
    size, trunk, side, left = (BODY, EDGE + 5, EDGE + 20, EDGE + 37) if small else (LINE, EDGE + 5, EDGE + 23, EDGE + 46)
    rows, y = [], 70 if small else 74
    for row in d["log"]:
        text = f'{row["name"]} {row["text"]}'.strip()
        lines = wrap(text, SMALL - EDGE - left, size) if small else [text]
        rows.append((y, lines, row))
        y += 18 * len(lines) + 24 if small else 30
    title = f"{label}. " + " ".join(f'{" ".join(lines)}, {row["when"]}.' for _, lines, row in rows)
    card = Card(SMALL if small else WIDE, y - (16 if small else 14), title, colors, small)
    card.alt = alt  # a list this long is better read as a list
    card.head(label, command)

    dots = [y - 5 for y, _, _ in rows]
    line = dict(fill="none", stroke=colors["lit"], stroke_width=2, class_="in")
    card.add("path", d=f"M{trunk} {dots[0]}V{dots[-1]}", **line)
    branch = [dot for dot, (_, _, row) in zip(dots, rows) if row.get("side")]
    if branch:
        out, back = branch[-1] + 6, branch[0] - 6  # where the branch leaves its last dot and its first
        bend = f"C{trunk} {back - 9} {side} {back - 9} {side} {back}V{out}C{side} {out + 9} {trunk} {out + 9} {trunk} {out + 18}"
        card.add("path", d=f"M{trunk} {back - 18}{bend}", **line, style="--d:.3s")
    ring = dict(x=trunk - 8, y=dots[0] - 8, width=16, height=16, rx=4)
    card.add("rect", **ring, fill=colors["page"])
    card.add("rect", **ring, fill="none", stroke=colors["lit"], stroke_width=1.4)
    for i, (y, lines, row) in enumerate(rows):
        delay, name = .15 + i * .1, row["name"]
        limit = None if small else card.right - len(row["when"]) * NOTE * ROOM - 8  # the date starts here
        card.bullet((side if row.get("side") else trunk) - 5, dots[i] - 5, 10, delay)
        for n, text in enumerate(lines):
            if n == 0 and name:
                card.text(left, y, name, size, bold=True, delay=delay)
                if text != name:
                    card.text(left + length(name + " ", size), y, text[len(name) + 1:], size, delay=delay, limit=limit)
            else:
                card.text(left, y + 18 * n, text, size, delay=delay, limit=limit)
        if small:
            card.text(left, y + 18 * len(lines) - 2, row["when"], NOTE, colors["soft"], delay=delay)
        else:
            card.text(card.right, y, row["when"], NOTE, colors["soft"], delay=delay, anchor="end")
    return card


def section(which):
    def draw(d, colors, small):
        label, command, alt = d["heads"][which]
        card = Card(SMALL if small else WIDE, 48, alt, colors, small)
        card.head(label, command)
        return card
    return draw


def in_front(d):
    return [p for p in d["projects"] if "command" in p]


def project(p):
    """A project with a command to copy, as a card that stands up. Two share a row."""
    def draw(d, colors, small):
        width = SMALL if small else WIDE // 2
        left, room, facts = EDGE + 16, width - 2 * EDGE - 32, [p["language"]] + p.get("tags", [])
        lines = wrap(p["text"], room, BODY)
        tall = len(lines) if small else max(len(wrap(other["text"], room, BODY)) for other in in_front(d))
        y = 53 + tall * 19
        card = Card(width, y + 78, f'{p["name"]}. {p["text"]} {p["command"]}. {", ".join(facts)}.', colors, small)
        card.key(y + 64, radius=14)
        card.text(left, 34, p["name"], HEAD, bold=True, limit=width - left - 42)
        for i, shade in enumerate(("dim", "lit", "hot")):
            card.bullet(width - left - 34 + i * 12, 23, 10, .5 + i * .25, colors[shade])
        for i, line in enumerate(lines):
            card.text(left, 59 + i * 19, line, BODY, colors["soft"], delay=.1, limit=width - left)
        card.board(left, y, room, 30, 8)
        card.text(left + 10, y + 19.5, "$", NOTE, colors["soft"], delay=.3)
        card.text(left + 23, y + 19.5, p["command"], NOTE, delay=.3, limit=width - left - 8)
        card.bullet(left, y + 42.5, delay=.4)
        x = left + 15
        for i, fact in enumerate(facts):
            card.text(x, y + 51, fact, NOTE, colors["soft"] if i else None, delay=.4, limit=width - left)
            x += length(fact, NOTE) + 14
        return card
    return draw


def project_row(p):
    def draw(d, colors, small):
        title = f'{p["name"]}. {p["text"]} {p["language"]}.'
        lines = wrap(p["text"], 302, BODY) if small else [p["text"]]
        card = Card(SMALL if small else WIDE, 48 + 18 * len(lines) if small else 46, title, colors, small)
        card.text(EDGE, 28, p["name"], LINE, bold=True)
        card.text(card.right, 28, p["language"], NOTE, colors["soft"], anchor="end")
        for i, line in enumerate(lines):
            card.text(EDGE if small else EDGE + 64, 49 + i * 18 if small else 28, line, BODY, colors["soft"])
        card.rule(card.height - .5)
        return card
    return draw


def stack(d, colors, small):
    label, command = d["heads"]["stack"]
    icons = json.loads((ROOT / "scripts/icons.json").read_text(encoding="utf-8"))["icons"]
    per, half = 3, 51
    rows = (len(d["stack"]) + per - 1) // per
    card = Card(SMALL if small else WIDE // 2, 50 + 78 * rows, f'{label}. {", ".join(d["stack"])}.', colors, small)
    card.head(label, command)
    step = (card.right - EDGE - 2 * half) / (per - 1)
    for i, item in enumerate(d["stack"]):
        x, y, delay = EDGE + half + i % per * step, 64 + i // per * 78, .1 + i * .08
        if item in icons:
            card.add("path", d=icons[item]["path"], transform=f"translate({num(x - 15)} {y}) scale(1.25)", fill=colors["ink"],
                     class_="in", style=f"--d:{num(delay)}s")
        elif item != "ChromaDB":
            raise SystemExit(f"scripts/icons.json has no icon for {item!r}")
        else:
            spots = [(x - 15 + (n * 4 + column) * 4.4, y + 4 + line * 4.4) for n, glyph in enumerate(CHROMA)
                     for line, bits in enumerate(glyph.split()) for column, bit in enumerate(bits) if bit == "1"]
            card.squares(spots, 4.4, colors["ink"], delay)
        card.text(x, y + 49, item, NOTE, delay=delay, anchor="middle")
    return card


def shares(sizes):
    """The two main languages by name and the rest, if any, as one, each with its share of a hundred squares."""
    total, ordered = sum(sizes.values()), sorted(sizes.items(), key=lambda item: -item[1])
    rows = [(name, value * 100 / total) for name, value in ordered[:2]]
    if ordered[2:]:
        rows.append(("other", 100 - sum(share for _, share in rows)))
    counts = [int(share) for _, share in rows]
    for i in sorted(range(len(rows)), key=lambda i: counts[i] - rows[i][1])[:100 - sum(counts)]:
        counts[i] += 1
    return [(name, f"{share:.1f}%", count) for (name, share), count in zip(rows, counts)]


def languages(d, colors, small):
    """A hundred squares, one for each percent."""
    label, command = d["heads"]["languages"]
    rows, note = shares(d["languages"]["bytes"]), d["languages"]["note"]
    title = f'{label}. {", ".join(f"{name} {share}" for name, share, _ in rows)}. {note}.'
    per, pitch = (20, spread(20)(SMALL)) if small else (10, 20.2)
    foot, side = 62 + 100 // per * pitch, EDGE + 10 * 20.2 + 16
    last = foot + 17 + 20 * ((len(rows) + 1) // 2)  # on a phone two languages share a line, and the note has one of its own
    card = Card(SMALL if small else WIDE // 2, last + 15 if small else 50 + 78 * 3, title, colors, small)
    card.head(label, command)
    done, x, y = 0, EDGE, foot + 17
    for i, ((name, share, count), tone) in enumerate(zip(rows, colors["shares"])):
        for part in range(done, done + count, 10):
            cells = range(part, min(part + 10, done + count))
            card.squares([(EDGE + n % per * pitch, 62 + n // per * pitch) for n in cells], pitch, tone, .1 + part * .012)
        done += count
        if small:
            if i == 2:
                x, y = EDGE, y + 20
            card.bullet(x, y - 9.5, 10, .2, tone)
            card.text(x + 16, y, name, BODY, delay=.2)
            card.text(x + 16 + length(name + " ", BODY), y, share, BODY, colors["soft"], delay=.2)
            x += 40 + length(f"{name} {share}", BODY)
        else:
            card.bullet(side, 63 + i * 46, 10, .2 + i * .3, tone)
            card.text(side + 17, 73 + i * 46, name, BODY, bold=True, delay=.2 + i * .3)
            card.text(side + 17, 91 + i * 46, share, BODY, colors["soft"], delay=.2 + i * .3)
    card.text(EDGE, last if small else card.height - 6, note, NOTE, colors["soft"], delay=.2)
    return card


def link(item, per, light=False):
    """A key that opens another page; `per` of them share a row on a computer."""
    def draw(d, colors, small):
        card = Card(SMALL if small else round(WIDE / per, 2), 70, f'{item["label"]}: {item["shown"]}', colors, small)
        card.key(56, light)
        edge = card.right - 12
        card.text(EDGE + 14, 26, item["label"], LINE, colors["key_ink"] if light else None, bold=True, limit=edge)
        card.text(EDGE + 14, 44, item["shown"], NOTE, colors["key_soft" if light else "soft"], limit=edge)
        return card
    return draw


def footer(d, colors, small, count=0):
    """A push that really counts: every lit square above, and the ones in this bar."""
    per, rows = (36, 2) if small else (80, 1)
    pitch, total = spread(per)(SMALL if small else WIDE), count + per * rows
    command, done, alt = d["footer"]
    done = done.replace("{n}", str(total))
    card = Card(SMALL if small else WIDE, 62 + rows * pitch + 6, f"$ {command}. {done}", colors, small)
    card.alt = alt
    card.text(EDGE, 27, "$", LINE, colors["soft"])
    card.text(EDGE + 17, 27, command, LINE, bold=True)
    card.text(EDGE, 48, done, NOTE, colors["soft"], delay=.2)
    for part in range(0, total - count, 8):
        cells = range(part, min(part + 8, total - count))
        card.squares([(EDGE + i % per * pitch, 62 + i // per * pitch) for i in cells], pitch, colors["lit"], .2 + part * .012)
    return card


# ---- the page ----

def repo(d, p):
    return f'{d["github"].rstrip("/")}/{p["name"]}'


def cards(d):
    """The page in reading order, one list per paragraph: (name, how it is drawn, where it leads, width on a computer)."""
    site, front, keys = next((item["url"] for item in d["start"] if item["name"] == "com"), None), in_front(d), len(d["start"])
    if not site:
        raise SystemExit('profile.json: "start" needs one entry named "com", the name at the top leads there')
    return [
        [("hero", hero, site, "100%")],
        [("start-" + item["name"], link(item, keys, light=item is d["start"][0]), item["url"], f"{round(100 / keys, 2):g}%") for item in d["start"]],
        [("about", about, site + "/about-me", "100%")],
        [("projects", section("projects"), d["repos"], "100%")],
        [("project-" + p["name"], project(p), repo(d, p), "50%") for p in front],
        [("project-" + p["name"], project_row(p), repo(d, p), "100%") for p in d["projects"] if p not in front],
        [("stack", stack, d["repos"], "50%"), ("languages", languages, d["repos"], "50%")],
        [("links", section("links"), site, "100%")],
        [("link-" + item["name"], link(item, 2), item["url"], "50%") for item in d["links"]],
        [("footer", footer, d["source"], "100%")],
    ]


def draw_all(d, look=None):
    """{file name: SVG} for every card, in both themes and both sizes."""
    files, look = {}, look or d["look"]
    if look not in PALETTES:
        raise SystemExit(f'profile.json: "look" is one of {", ".join(PALETTES)}')
    for theme, colors in PALETTES[look].items():
        for small in (False, True):
            count = 0
            for name, draw, _, _ in sum(cards(d), []):
                card = draw(d, colors, small, count) if draw is footer else draw(d, colors, small)
                count += card.count
                files[f'{name}{"-small" if small else ""}-{theme}.svg'] = card.svg()
    return files


def picture(name, alt, width):
    """Four files, one place. The small card is for a phone and for the narrow column beside the sidebar on a tablet.

    For people who picked a GitHub theme by hand, GitHub rewrites every media text that holds "prefers-color-scheme: dark"
    and drops the screen width from it. Written without the space it is left alone, so a computer never gets a phone card.
    """
    screens = ("(max-width: 600px)", "(min-width: 768px) and (max-width: 880px)")
    small_dark = ", ".join(f"{screen} and (prefers-color-scheme:dark)" for screen in screens)
    return tag("picture", tag("source", media=small_dark, srcset=f"assets/{name}-small-dark.svg", width="100%").replace("/>", ">")
               + tag("source", media=", ".join(screens), srcset=f"assets/{name}-small-light.svg", width="100%").replace("/>", ">")
               + tag("source", media="(prefers-color-scheme: dark)", srcset=f"assets/{name}-dark.svg").replace("/>", ">")
               + tag("img", src=f"assets/{name}-light.svg", alt=alt, width=width, align="top").replace("/>", ">"))


def plain_text(d):
    """The same words as text, under real headings: to copy, to search, to be read aloud, and for anything that sees no pictures."""
    def entry(row):
        name = row["name"].rstrip(":")
        return f'- {row["when"]}: ' + (f'**{name}**, {row["text"]}' if row["name"].endswith(":") else row["text"])

    def listed(p):
        facts = ", ".join([p["language"]] + p.get("tags", []))
        return f'- [{p["name"]}]({repo(d, p)}): {p["text"]} {facts}.' + (f' `{p["command"]}`' if "command" in p else "")

    def links(items):
        return "\n".join(f'- {item["label"]}: [{item["shown"]}]({item["url"]})' for item in items)

    sizes = ", ".join(f"{name} {share}" for name, share, _ in shares(d["languages"]["bytes"]))
    parts = {
        d["name"]: f'{d["role"]}. {d["tagline"]} {d["open_to"]}. {d["where"]}.\n\n{links(d["start"])}',
        "about": "\n".join(map(entry, d["log"])),
        "projects": "\n".join(map(listed, d["projects"])),
        "stack": ", ".join(d["stack"]),
        "languages": f'{sizes} ({d["languages"]["note"]})',
        "links": links(d["links"]),
    }
    text = "\n\n".join(f'### {d["heads"][key][0].capitalize() if key in d["heads"] else key}\n\n{body}' for key, body in parts.items())
    return f'<details>\n<summary>{d["plain"]["summary"]}</summary>\n\n{text}\n\n{d["plain"]["made"]}\n\n</details>'


def readme(d):
    colors, page = PALETTES["bone"]["dark"], []
    for paragraph in cards(d):
        # no space between the cards of a row: two halves and three thirds fill the column exactly
        row = "".join(tag("a", picture(name, draw(d, colors, False).alt, width), href=url)
                      for name, draw, url, width in paragraph)
        page.append(tag("p", row))
    return "\n\n".join(page + [plain_text(d)]) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--look", choices=PALETTES, help="palette (default: the one in profile.json)")
    parser.add_argument("--out", type=Path, default=ROOT, help="folder to write to (default: this repository)")
    options = parser.parse_args()
    d = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
    assets, files = options.out / "assets", draw_all(d, options.look)
    if (options.out / "README.md").exists() and not (assets / "hero-dark.svg").exists():
        raise SystemExit(f"{options.out} holds another README.md, choose an empty folder")
    assets.mkdir(parents=True, exist_ok=True)
    for name, svg in files.items():
        (assets / name).write_text(svg, encoding="utf-8")
    (options.out / "README.md").write_text(readme(d), encoding="utf-8")
    sizes = [len(svg.encode()) for svg in files.values()]
    print(f"{len(files)} cards, {sum(sizes) // 1024} KB, the largest {max(sizes) // 1024} KB")


if __name__ == "__main__":
    main()
