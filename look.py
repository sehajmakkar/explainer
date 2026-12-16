"""Fonts, colors, text helpers and icons shared by every scene."""
import io
import tempfile
import textwrap
from pathlib import Path

import numpy as np
from manim import *  # noqa: F403

HERE = Path(__file__).resolve().parent
BG, INK, MUTED, PANEL = "#000000", "#FFFFFF", "#8C8C8C", "#1C1C1C"
BLUE_, YELLOW_, GREEN_, RED_, TEAL_, PURPLE_ = "#58C4DD", "#FFF05A", "#83C167", "#FC6255", "#5CD0B3", "#B49CE0"
PALETTE = [BLUE_, YELLOW_, TEAL_, "#FF9A6B", PURPLE_, GREEN_]
MONO = "Menlo"


def color(i):
    return PALETTE[i % len(PALETTE)]


def _serif(name, family):
    """Computer Modern ships with matplotlib, but in TeX's old character order. Re-map it to Unicode once."""
    out = HERE / ".cache" / f"{family.replace(' ', '')}.ttf"
    if not out.exists():
        import matplotlib
        from fontTools.ttLib import TTFont
        f = TTFont(Path(matplotlib.get_data_path()) / "fonts/ttf" / f"{name}.ttf")
        names = set(f.getGlyphOrder())
        old = f.getBestCmap()
        keep = {c: g for c, g in old.items() if c < 127 and chr(c) not in "\"<>\\^_{|}~`"}
        keep.update({c: g for c, g in {
            0xA0: "space", 0x2018: "quoteleft", 0x2019: "quoteright", 0x201C: "quotedblleft", 0x201D: "quotedblright",
            0x2013: "endash", 0x2014: "emdash", 0xDF: "germandbls", 0xE6: "ae", 0xF8: "oslash"}.items() if g in names})
        for t in f["cmap"].tables:
            t.cmap = dict(keep) if t.platformID == 3 else {c: g for c, g in keep.items() if c < 127}
            if t.platformID == 3:
                t.platEncID = 1
        for n in f["name"].names:
            if n.nameID in (1, 3, 4, 6):
                n.string = family if n.nameID != 6 else family.replace(" ", "")
        out.parent.mkdir(exist_ok=True)
        tmp = out.with_suffix(f".{np.random.randint(1e9)}")
        f.save(tmp)
        tmp.replace(out)
    import manimpango
    manimpango.register_font(str(out))
    return family


SERIF, BOLD = _serif("cmr10", "Explainer Serif"), _serif("cmb10", "Explainer Serif Bold")


def nice(s):
    """Curly quotes, which the serif font draws properly."""
    import re
    s = " ".join(str(s).split()).replace("...", " . . .")
    s = re.sub(r'(^|[\s(\[])"', "\\1\u201c", s).replace('"', "\u201d")
    return re.sub(r"(^|[\s(\[])'", "\\1\u2018", s).replace("'", "\u2019")


class Para(VGroup):
    """Wrapped text that can find its own words, so they can be highlighted as they're spoken."""

    def __init__(self, s, size=30, col=INK, width=None, font=SERIF, align="center"):
        super().__init__()
        s = nice(s) if font != MONO else str(s)
        s = s.strip() or "."
        k = size / 96
        lines = [s]
        if width and font != MONO:
            chars = max(8, int(width / (size * 0.0066)))
            lines = textwrap.wrap(s, chars, break_long_words=False)
            if len(lines) > 1 and align == "center":   # no leftover single word on the last line
                even = textwrap.wrap(s, min(chars, len(s) // len(lines) + 6), break_long_words=False)
                lines = even if len(even) == len(lines) else lines
        # one Text for all lines keeps every baseline level
        t = Text("\n".join(lines), font=font, font_size=96, color=col, disable_ligatures=True, line_spacing=0.9).scale(k)
        glyphs, at = [g for g in t.submobjects if not isinstance(g, Dot)], 0
        self.rows, self.flat = [], "".join("".join(l.split()) for l in lines).lower()
        self.exact = len(glyphs) == len(self.flat)
        for l in lines:
            n = len("".join(l.split()))
            row = VGroup(*glyphs[at:at + n])
            at += n
            self.rows.append(row)
        if not self.exact:
            self.rows = [VGroup(*glyphs)]
        mid = max((r.width for r in self.rows if len(r)), default=0) / 2
        for r in self.rows:
            if len(r) and align == "center":
                r.set_x(mid)
            self.add(r)
        self.glyphs = glyphs
        if width and self.width > width:
            self.scale_to_fit_width(width)
        self.move_to(ORIGIN)

    def find(self, phrase):
        """The phrase's letters, one group per line it spans."""
        key = "".join(nice(phrase).split()).lower().strip(".,;:")
        i = self.flat.find(key) if key and self.exact else -1
        if i < 0:
            return []
        out, at = [], 0
        for r in self.rows:
            a, b = max(i, at), min(i + len(key), at + len(r))
            if a < b:
                out.append(VGroup(*r[a - at:b - at]))
            at += len(r)
        return out


def txt(s, size=30, col=INK, width=None, font=SERIF, align="center"):
    return Para(s, size, col, width, font, align)


def formula(tex, col=INK):
    """LaTeX-style maths through matplotlib, so no LaTeX install is needed."""
    import matplotlib
    matplotlib.use("svg")
    matplotlib.rcParams.update({"svg.fonttype": "path", "mathtext.fontset": "cm"})
    from matplotlib import mathtext
    buf = io.BytesIO()
    mathtext.math_to_image(f"${tex.strip().strip('$').strip()}$", buf, format="svg", dpi=72)
    f = Path(tempfile.mkdtemp()) / "f.svg"
    f.write_bytes(buf.getvalue())
    m = SVGMobject(str(f))
    return VGroup(*m.submobjects[1:]).set_fill(col, 1).set_stroke(width=0)   # [0] is the page background


def safe_formula(tex, col=INK, width=10, height=1.4):
    try:
        m = formula(tex, col).scale_to_fit_height(height)
    except Exception:
        m = txt(tex.replace("\\", ""), 40, col)
    return m.scale_to_fit_width(width) if m.width > width else m


# ------------------------------------------------------------------ icons --
G = "#D9D9D9"


def _f(m, c=G):
    return m.set_fill(c, 1).set_stroke(width=0)


def _l(m, c=G, w=4):
    return m.set_stroke(c, w).set_fill(opacity=0)


def _rect(w, h, r=0.08):
    return RoundedRectangle(corner_radius=min(r, w / 2.1, h / 2.1), width=w, height=h)


def _person():
    body = Intersection(Circle(0.5).move_to(DOWN * 0.62), Rectangle(width=2, height=0.62).move_to(DOWN * 0.31))
    return VGroup(_f(Circle(0.24).move_to(UP * 0.3)), _f(body))


def _robot():
    return VGroup(_l(_rect(1, 0.68, 0.18), w=6), _f(Circle(0.1).move_to(LEFT * 0.22)), _f(Circle(0.1).move_to(RIGHT * 0.22)),
                  _l(Line(UP * 0.34, UP * 0.55), w=6), _f(Circle(0.09).move_to(UP * 0.6)),
                  _f(_rect(0.1, 0.26).move_to(LEFT * 0.6)), _f(_rect(0.1, 0.26).move_to(RIGHT * 0.6)))


def _document():
    return VGroup(_l(_rect(0.78, 1)), *[_l(Line(LEFT * 0.24, RIGHT * x).shift(UP * y), w=3)
                                        for x, y in ((0.24, 0.25), (0.24, 0.05), (0.24, -0.15), (0.05, -0.32))])


def _database():
    e = lambda y: Ellipse(width=0.86, height=0.28).move_to(UP * y)
    arc = lambda y: ArcBetweenPoints([-0.43, y, 0], [0.43, y, 0], angle=1.15)
    return VGroup(_l(e(0.36)), _l(arc(0.08)), _l(arc(-0.16)), _l(arc(-0.4)),
                  _l(Line([-0.43, 0.36, 0], [-0.43, -0.4, 0])), _l(Line([0.43, 0.36, 0], [0.43, -0.4, 0])))


def _gear():
    teeth = [_f(_rect(0.17, 0.24, 0.03).move_to(UP * 0.42).rotate(a, about_point=ORIGIN)) for a in np.arange(0, TAU, TAU / 8)]
    return VGroup(*teeth, _l(Circle(0.28), w=12))


def _magnifier():
    return VGroup(_l(Circle(0.32).move_to([-0.1, 0.1, 0]), w=6), _l(Line([0.14, -0.14, 0], [0.46, -0.46, 0]), w=9))


def _poly(*pts, c=G, w=8):
    return _l(VMobject().set_points_as_corners([np.array([x, y, 0]) for x, y in pts]), c, w)


def _chart():
    return VGroup(*[_f(Rectangle(width=0.2, height=h).move_to([x, -0.45 + h / 2, 0]))
                    for x, h in ((-0.3, 0.35), (0, 0.62), (0.3, 0.95))])


def _chat():
    return VGroup(_l(_rect(1.1, 0.72, 0.16).shift(UP * 0.1)), _f(Polygon([-0.3, -0.25, 0], [0, -0.25, 0], [-0.32, -0.5, 0])),
                  *[_f(Circle(0.055).move_to([x, 0.1, 0])) for x in (-0.22, 0, 0.22)])


def _clock():
    return VGroup(_l(Circle(0.48), w=5), _l(Line(ORIGIN, UP * 0.3), w=5), _l(Line(ORIGIN, RIGHT * 0.2), w=5))


def _money():
    return VGroup(_l(Circle(0.48), w=5), Text("$", font=SERIF, font_size=44, color=G))


def _lock():
    return VGroup(_f(_rect(0.78, 0.56).shift(DOWN * 0.2)), _l(Arc(0.24, 0, PI).shift(UP * 0.08), w=8))


def _warning():
    return VGroup(_l(Triangle().scale(0.56).round_corners(0.06), "#FFB454", 5),
                  _l(Line(UP * 0.17, DOWN * 0.07), "#FFB454", 6), _f(Circle(0.04).move_to(DOWN * 0.18), "#FFB454"))


def _laptop():
    return VGroup(_l(_rect(0.96, 0.62).shift(UP * 0.12)), _f(_rect(1.3, 0.1, 0.04).shift(DOWN * 0.28)))


def _bulb():
    return VGroup(_l(Circle(0.33).shift(UP * 0.14), YELLOW_, 5), *[_l(Line([-x, y, 0], [x, y, 0]), w=5)
                                                                    for x, y in ((0.14, -0.28), (0.14, -0.38), (0.07, -0.48))])


def _target():
    return VGroup(_l(Circle(0.48)), _l(Circle(0.28)), _f(Circle(0.1), RED_))


def _flask():
    return VGroup(_poly((-0.12, 0.48), (-0.12, 0.12), (-0.42, -0.45), (0.42, -0.45), (0.12, 0.12), (0.12, 0.48), w=5),
                  _f(Polygon([-0.27, -0.2, 0], [0.27, -0.2, 0], [0.37, -0.4, 0], [-0.37, -0.4, 0]), TEAL_))


def _book():
    return VGroup(_poly((0, 0.3), (-0.55, 0.42), (-0.55, -0.35), (0, -0.45), (0.55, -0.35), (0.55, 0.42), (0, 0.3), w=5),
                  _l(Line(UP * 0.3, DOWN * 0.45), w=4))


def _mail():
    return VGroup(_l(_rect(1.05, 0.7, 0.06)), _poly((-0.5, 0.31), (0, -0.06), (0.5, 0.31), w=4))


def _scale():
    pan = lambda x: VGroup(_l(Line([x, 0.36, 0], [x - 0.2, -0.05, 0]), w=3), _l(Line([x, 0.36, 0], [x + 0.2, -0.05, 0]), w=3),
                           _f(Intersection(Circle(0.22).move_to([x, -0.05, 0]), Rectangle(width=1, height=0.3).move_to([x, -0.2, 0]))))
    return VGroup(_l(Line(UP * 0.48, DOWN * 0.45), w=5), _l(Line([-0.45, 0.36, 0], [0.45, 0.36, 0]), w=5),
                  pan(-0.45), pan(0.45), _f(_rect(0.5, 0.08, 0.03).move_to(DOWN * 0.46)))


def _funnel():
    return VGroup(_poly((-0.5, 0.42), (0.5, 0.42), (0.11, -0.05), (0.11, -0.45), (-0.11, -0.3), (-0.11, -0.05), (-0.5, 0.42), w=5))


def _shield():
    return VGroup(_poly((0, 0.5), (0.42, 0.34), (0.4, -0.08), (0.25, -0.33), (0, -0.5), (-0.25, -0.33), (-0.4, -0.08),
                        (-0.42, 0.34), (0, 0.5), w=5), _poly((-0.16, 0.02), (-0.03, -0.13), (0.2, 0.18), c=GREEN_, w=7))


def _code():
    return VGroup(_poly((-0.3, 0.3), (-0.55, 0), (-0.3, -0.3), w=7), _poly((0.3, 0.3), (0.55, 0), (0.3, -0.3), w=7),
                  _l(Line([-0.09, -0.38, 0], [0.09, 0.38, 0]), BLUE_, 7))


def _network():
    hub, pts = Circle(0.13), [np.array([np.cos(a), np.sin(a), 0]) * 0.46 for a in np.arange(0.3, TAU, TAU / 5)]
    return VGroup(*[_l(Line(ORIGIN, p), w=3) for p in pts], _f(hub, BLUE_), *[_f(Circle(0.09).move_to(p)) for p in pts])


def _house():
    return VGroup(_f(Polygon([-0.58, 0.02, 0], [0, 0.5, 0], [0.58, 0.02, 0])),
                  _f(Difference(Rectangle(width=0.8, height=0.5).shift(DOWN * 0.23), Rectangle(width=0.2, height=0.32).shift(DOWN * 0.33))))


def _tools():
    return VGroup(_l(Line([-0.36, -0.36, 0], [0.16, 0.16, 0]), w=13), _l(Arc(0.2, -0.6, 4.4).rotate(PI * 0.6, about_point=ORIGIN).move_to([0.27, 0.27, 0]), w=10))


def _puzzle():
    return VGroup(_f(Union(Square(0.62), Circle(0.14).move_to(RIGHT * 0.4), Circle(0.14).move_to(UP * 0.4))))


def _grow():
    return VGroup(_poly((-0.5, -0.35), (-0.15, 0), (0.08, -0.15), (0.48, 0.36), c=GREEN_, w=7),
                  _poly((0.2, 0.36), (0.48, 0.36), (0.48, 0.08), c=GREEN_, w=7))


def _fall():
    return VGroup(_poly((-0.5, 0.35), (-0.15, 0), (0.08, 0.15), (0.48, -0.36), c=RED_, w=7),
                  _poly((0.2, -0.36), (0.48, -0.36), (0.48, -0.08), c=RED_, w=7))


ICONS = {
    "person": _person, "team": lambda: VGroup(_person().scale(0.8).shift(LEFT * 0.5), _person().scale(0.8).shift(RIGHT * 0.5), _person()),
    "robot": _robot, "document": _document, "database": _database, "gear": _gear, "search": _magnifier,
    "check": lambda: VGroup(_poly((-0.35, -0.02), (-0.08, -0.3), (0.42, 0.34), c=GREEN_, w=11)),
    "cross": lambda: VGroup(_poly((-0.3, -0.3), (0.3, 0.3), c=RED_, w=11), _poly((-0.3, 0.3), (0.3, -0.3), c=RED_, w=11)),
    "chart": _chart, "chat": _chat, "clock": _clock, "money": _money, "lock": _lock, "warning": _warning,
    "laptop": _laptop, "idea": _bulb, "target": _target, "experiment": _flask, "book": _book, "mail": _mail,
    "balance": _scale, "filter": _funnel, "shield": _shield, "code": _code, "network": _network, "house": _house,
    "tools": _tools, "puzzle": _puzzle, "growth": _grow, "decline": _fall,
}


def icon(name, size=1.0):
    m = ICONS[name]()
    return m.scale(size / max(m.height, m.width * 0.8)).move_to(ORIGIN)
