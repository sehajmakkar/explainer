"""The free-form stage. A director (Claude) invents each drawing from simple things, and says on which spoken words
they appear, move or change. It's data, not code, so a script can never run anything on this Mac.

DIRECTING.md describes the language. check() finds mistakes without drawing the video.
"""
import copy
import re

from look import *  # noqa: F403

COLORS = {"blue": BLUE_, "yellow": YELLOW_, "green": GREEN_, "red": RED_, "teal": TEAL_, "purple": PURPLE_,
          "orange": "#FF9A6B", "white": INK, "grey": MUTED, "gray": MUTED}
KINDS = ("box", "circle", "text", "title", "icon", "dot", "row", "col", "grid", "ring", "tree", "file", "cylinder", "code",
         "bubble", "bar", "number", "arrow", "line", "brace", "zone")
VERBS = ("add", "move", "send", "walk", "mark", "pulse", "dim", "undim", "focus", "hide", "set", "count", "merge", "cross")
LINKS = ("arrow", "line")
LOOSE = ("arrow", "line", "brace", "zone", "dot")      # may overlap other things


def plain(s):
    return " ".join(re.sub(r"[^a-z0-9 ]", "", re.sub(r"[-—/]", " ", str(s).lower())).split())


def listed(x):
    return x if isinstance(x, list) else [x]


def find_cue(say, cue):
    """Where a phrase starts in a line, as a letter position. None if it isn't there."""
    words = [(m.start(), plain(m[0])) for m in re.finditer(r"[^\s—/-]+", say)]
    words = [w for w in words if w[1]]
    want = plain(cue).split()
    for i in range(len(words) - len(want) + 1):
        if want and [w for _, w in words[i:i + len(want)]] == want:
            return words[i][0]


def cue_clock(wav, say):
    """A function from letter position to seconds, using the pauses in the recording as landmarks."""
    import soundfile as sf
    from voice import spans, spoken
    audio, rate = sf.read(wav, dtype="float32")
    total = len(audio) / rate
    bits = [(m.start(), m[0]) for m in re.finditer(r"[^.!?:;,]+[.!?:;,]*(?:\s+|$)|[.!?:;,]+\S*\s*", say)]
    marks = [(0, 0.05), (len(say), total - 0.1)]
    for size in (bits, [b for b in bits if b[0] == 0 or re.search(r"[.!?]\s*$", say[:b[0]])]):
        edges = [b[0] for b in size] + [len(say)]
        got = spans(audio, rate, [spoken(say[a:b]) for a, b in zip(edges, edges[1:])]) if len(size) > 1 else None
        if got:
            marks = [m for (a, b), (p, q) in zip(zip(edges, edges[1:]), got) for m in ((a, p), (b - 1, q))]
            break
    xs, ys = zip(*sorted(marks))
    return lambda p: float(np.interp(p, xs, ys))


class Actor(VGroup):
    kind, label, parts, spec, round = "", None, (), None, False


def shape(m, col, fill=0.25, w=3):
    m.set_stroke(col, w, 1).set_fill(col, fill)
    m.tint = True
    return m


def fit(text, size, w, h, col=INK, font=SERIF, align="center"):
    t = txt(text, size, col, w, font, align) if font == SERIF else Text(str(text), font=font, font_size=96, color=col).scale(size / 96)
    if t.width > w:
        t.scale_to_fit_width(w)
    if t.height > h:
        t.scale_to_fit_height(h)
    return t


def make(s):
    """Build one thing, centered on the origin."""
    k, text, a = s["kind"], str(s.get("text", "")), Actor()
    col = COLORS.get(s.get("color"), BLUE_)
    a.kind, a.spec = k, s
    size = float(s.get("size", 28))
    if k in ("text", "title"):
        a.label = txt(text, float(s.get("size", 64 if k == "title" else 32)), COLORS.get(s.get("color"), INK), float(s.get("w", 11)))
        a.add(a.label)
    elif k in ("box", "circle", "cylinder", "file"):
        w = float(s.get("w", min(3.4, max(1.5, 0.2 * len(text) * size / 28 + 0.6))))
        h = float(s.get("h", {"box": 0.95, "circle": w, "cylinder": 1.3, "file": 1.5}[k]))
        if k == "box":
            body = shape(RoundedRectangle(corner_radius=min(0.1, h / 4), width=w, height=h), col)
        elif k == "circle":
            h = w = float(s.get("w", 1.1))
            body, a.round = shape(Circle(radius=w / 2), col), True
        elif k == "file":
            c = min(w, h) * 0.2
            body = shape(Polygon([0, 0, 0], [w, 0, 0], [w, h - c, 0], [w - c, h, 0], [0, h, 0]), col)
            fold = VMobject().set_points_as_corners([[w - c, h, 0], [w - c, h - c, 0], [w, h - c, 0]])
            body = VGroup(body, shape(fold, col, 0))
        else:
            e = h * 0.12
            side = VGroup(Line([-w / 2, h / 2 - e, 0], [-w / 2, e - h / 2, 0]), Line([w / 2, h / 2 - e, 0], [w / 2, e - h / 2, 0]),
                          Arc(radius=1, start_angle=PI, angle=PI).stretch_to_fit_width(w).stretch_to_fit_height(e).move_to([0, e / 2 - h / 2, 0]))
            fill = Rectangle(width=w, height=h - 2 * e, stroke_width=0)
            body = VGroup(*[shape(x, col, 0) for x in side], shape(Ellipse(width=w, height=2 * e).move_to([0, h / 2 - e, 0]), col))
            fill.set_fill(col, 0.25).tint = True
            body.add_to_back(fill)
        a.add(body.move_to(ORIGIN))
        rows = s.get("rows") or []
        if text:
            a.label = fit(text, size, w - 0.25, h - 0.2) if not rows else txt(text, size)   # over rows, always one line
            if rows and a.label.width > w - (0.5 * min(w, h) if k == "file" else 0.25):
                a.label.scale_to_fit_width(w - (0.5 * min(w, h) if k == "file" else 0.25))
            a.add(a.label.move_to(body.get_center() if not rows else body.get_top() + DOWN * 0.38))
        if rows:
            step = (h - 0.75) / len(rows)
            a.parts = [fit(r, size * 0.72, w - 0.3, step * 0.8, INK, MONO).move_to([0, h / 2 - 0.7 - step * (i + 0.5) + 0.05, 0]) for i, r in enumerate(rows)]
            a.add(*a.parts)
    elif k == "icon":
        pic = icon(s.get("name", "gear"), float(s.get("w", 1.0)))
        if "color" in s:
            for m in pic.family_members_with_points():
                m.set_color(col)
        a.add(pic)
        if text:
            a.label = fit(text, size, float(s.get("label_w", 2.8)), 0.9)
            a.add(a.label.next_to(pic, DOWN, buff=0.15))
    elif k == "dot":
        a.add(Dot(radius=float(s.get("r", 0.12)), color=col))
        a.round = True
        if text:
            a.label = fit(text, size * 0.85, 3, 0.5)
            a.add(a.label.next_to(a[0], {"left": LEFT, "right": RIGHT, "below": DOWN}.get(s.get("side"), UP), buff=0.12))
    elif k in ("row", "col", "grid"):
        items = s.get("items") or [""] * int(s.get("n", 4))
        w, h = float(s.get("w", max([0.7, *[0.17 * len(str(i)) * size / 28 + 0.4 for i in items]]))), float(s.get("h", 0.7))
        for i in items:
            c = Actor(shape(Rectangle(width=w, height=h), col))
            c.kind, c.spec = "box", {}
            if str(i):
                c.label = fit(i, size, w - 0.12, h - 0.12)
                c.add(c.label)
            a.add(c)
        gap = float(s.get("gap", 0))
        a.arrange_in_grid(cols={"row": len(items), "col": 1}.get(k, int(s.get("cols", 4))), buff=gap)
        a.parts = list(a.submobjects)
        if text:
            a.label = txt(text, size, MUTED).next_to(a, UP, buff=0.18)
            a.add(a.label)
    elif k == "ring":
        labels = s.get("items") or [""] * int(s.get("n", 6))
        r, nr = float(s.get("r", 2.0)), float(s.get("node", 0.42))
        a.rim = shape(Circle(radius=r), MUTED, 0)
        a.add(a.rim)
        for i, l in enumerate(labels):
            t = TAU / 4 - TAU * i / len(labels)
            c = Actor(Circle(radius=nr, fill_color=BG, fill_opacity=1, stroke_width=0), shape(Circle(radius=nr), col, 0.2))
            c.kind, c.spec, c.round = "circle", {}, True
            if str(l):
                c.label = fit(l, size, nr * 1.6, nr * 1.2)
                c.add(c.label)
            a.add(c.move_to([r * np.cos(t), r * np.sin(t), 0]))
        a.parts = list(a.submobjects[1:])
    elif k == "tree":
        levels, gap, nr = int(s.get("levels", 3)), float(s.get("gap", 0.9)), float(s.get("node", 0.26))
        names, width, spots = s.get("items") or [], float(s.get("w", 5)), []
        for d in range(levels):
            spots += [[(i + 0.5) / 2 ** d * width - width / 2, -d * gap, 0] for i in range(2 ** d)]
        a.add(*[Line(spots[(i - 1) // 2], p, stroke_width=3, color=G) for i, p in enumerate(spots) if i])
        for i, p in enumerate(spots):
            c = Actor(Circle(radius=nr, fill_color=BG, fill_opacity=1, stroke_width=0), shape(Circle(radius=nr), col, 0.2))
            c.kind, c.spec, c.round = "circle", {}, True
            if i < len(names) and str(names[i]):
                c.label = fit(names[i], size, nr * 1.6, nr * 1.2)
                c.add(c.label)
            a.add(c.move_to(p))
            a.parts = [*a.parts, c]
    elif k == "code":
        lines, rows = s.get("items") or text.split("\n"), VGroup()
        for i, l in enumerate(lines):
            c = str(l).expandtabs(2)
            t = Text(c.strip() or ".", font=MONO, font_size=96, color=INK if c.strip() else BG).scale(size * 0.8 / 96)
            rows.add(t.move_to([(len(c) - len(c.lstrip())) * 0.0054 * size, -i * size * 0.0185, 0], aligned_edge=LEFT))
        if rows.width > float(s.get("w", 11)) - 0.5:
            rows.scale_to_fit_width(float(s.get("w", 11)) - 0.5)
        panel = RoundedRectangle(corner_radius=0.1, width=float(s.get("w", rows.width + 0.6)), height=rows.height + 0.5,
                                 fill_color=PANEL, fill_opacity=1, stroke_color="#555555", stroke_width=1.5)
        rows.move_to(panel).align_to(panel.get_left() + RIGHT * 0.28, LEFT)
        a.parts = list(rows)
        a.add(panel, *rows)
    elif k == "bubble":
        t = txt(text, size, INK, float(s.get("w", 4.5)), align="left")
        a.label = t
        a.add(shape(RoundedRectangle(corner_radius=0.16, width=t.width + 0.5, height=t.height + 0.4), col), t)
        if s.get("who"):
            a.add(txt(s["who"], size * 0.72, col).next_to(a[0], UP, buff=0.1).align_to(a[0], LEFT))
    elif k == "bar":
        a.add(shape(Rectangle(width=float(s.get("w", 3)), height=float(s.get("h", 0.5))), col, 0.75, 0))
        if text:
            a.label = txt(text, size).next_to(a[0], LEFT, buff=0.2)
            a.add(a.label)
        if s.get("value") is not None:
            a.value = txt(s["value"], size).next_to(a[0], RIGHT, buff=0.18)
            a.add(a.value)
    elif k == "number":
        a.n = float(s.get("value", 0))
        a.label = txt(number(a.n, s), float(s.get("size", 60)), COLORS.get(s.get("color"), INK))
        a.add(a.label)
    if s.get("note") and k not in LOOSE:
        a.add(txt(s["note"], size * 0.75, MUTED, max(a.width + 1, 2.5)).next_to(a, DOWN, buff=0.12))
    return a


def number(n, s):
    return f"{s.get('before', '')}{n:,.0f}{s.get('after', '')}"


def remember(m):
    """Keep every part's own opacity, so things can be dimmed and brought back."""
    for x in m.get_family():
        x.base = (x.get_fill_opacity(), x.get_stroke_opacity())
    return m


def faded(m, k):
    for x in m.get_family():
        f, s = getattr(x, "base", (1, 1))
        x.set_fill(opacity=f * k, family=False).set_stroke(opacity=s * k, family=False)
    return m


def painted(m, col):
    tints = [x for x in m.get_family() if getattr(x, "tint", False)]
    for x in tints or m.family_members_with_points():
        if x.get_stroke_opacity() > 0 and x.get_stroke_width() > 0:
            x.set_stroke(col, family=False)
        if x.get_fill_opacity() > 0:
            x.set_fill(col, family=False)
    return m


class Stage:
    """Mixed into scenes.Board, which has the timing helpers."""

    def draw_stage(self, s):
        self.cast, self.dimmed, self.inside, self.notes = {}, set(), set(), []
        if s.get("heading"):
            h = self.heading(s)
            self.add(h)
            self.play(Write(h), run_time=0.01) if self.still else None
            self.head = h
        else:
            self.head = None
        first, self.quiet, self.final = True, 0, (s, *s.get("items", []))[-1]
        for ln in (s, *s.get("items", [])):
            self.speak_line(ln, [Write(self.head)] if first and self.head else [])
            first = False

    def speak_line(self, ln, opening):
        said = self.job["lines"][self.line]
        self.line += 1
        start, end = self.now, self.now + said["dur"] + 0.28
        self.sounds.append([start, said["wav"], said["text"], said["dur"]])
        clock = cue_clock(said["wav"], ln["say"]) if not self.still else lambda p: said["dur"] * p / max(1, len(ln["say"]))
        beats = []
        for i, d in enumerate(ln.get("do") or []):
            p = find_cue(ln["say"], d["on"]) if d.get("on") else (0 if not beats else None)
            t = clock(p) if p is not None else (beats[-1][0] if beats else 0)
            beats.append((max(0, t - 0.2), d))
        beats.sort(key=lambda b: b[0])
        if self.still:   # quiet stretches, also from one line into the next
            for at, d in [*beats, (said["dur"], None)]:
                gap = self.quiet + at
                if gap > 5 and (d or ln is self.final):
                    self.notes.append(f'nothing happens for {gap:.0f} seconds before {repr(d.get("on", "this line")) if d else "the end"} in "{" ".join(ln["say"].split()[:6])}..."')
                if d:
                    self.quiet = -at
            self.quiet += said["dur"] + 0.28
        if opening:
            self.play(*opening, run_time=0.7)
        i = 0
        while i < len(beats):
            same = [beats[i][1]]
            while i + 1 < len(beats) and beats[i + 1][0] - beats[i][0] < 0.12:
                i += 1
                same.append(beats[i][1])
            self.fill(start + beats[i][0])
            stop = start + beats[i + 1][0] if i + 1 < len(beats) else end - 0.1
            groups = self.grouped(same)
            for g in groups:
                room = max(0.3, (stop - self.now) / len(groups)) if len(groups) > 1 else max(0.3, stop - self.now)
                anims, secs, after = [], 0.3, []
                for d in g:
                    got, t, done = self.act(d)
                    anims += got
                    secs = max(secs, t)
                    after += done
                if anims:
                    self.play(*anims, run_time=min(secs, room))
                for f in after:
                    f()
                # exactly what's on stage, once each: animations leave wrappers behind that would draw things twice
                self.mobjects = [m for m in (self.head, *self.cast.values()) if m is not None]
            i += 1
        self.fill(end)
        self.look_over(ln)

    def ids(self, d, coming=()):
        """Everything an action touches."""
        out = set()

        def walk(x):
            if isinstance(x, str):
                out.add(x.split(".")[0])
            elif isinstance(x, dict):
                for v in x.values():
                    walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)
        walk({k: v for k, v in d.items() if k != "on"})
        known = set(self.cast) | set(coming) | {a.get("id") for a in listed(d.get("add", [])) if isinstance(a, dict)}
        return set(known) if d.get("focus") or "all" in out else out & known

    def grouped(self, ds):
        """Actions on the same words happen together, unless they touch the same thing."""
        groups, busy = [[]], set()
        for d in ds:
            mine, new = self.ids(d, busy), {a.get("id") for a in listed(d.get("add", [])) if isinstance(a, dict)}
            if (mine | new) & busy or ("hide" in d and groups[-1] and "add" in groups[-1][-1]):
                groups.append([])
                busy = set()
            groups[-1].append(d)
            busy |= mine | new
        return [g for g in groups if g]

    def get(self, name):
        """A thing, or one part of it: "ring.2"."""
        name, _, part = str(name).partition(".")
        m = self.cast[name]
        return m.parts[int(part)] if part else m

    def many(self, names):
        out = []
        for n in listed(names):
            if n == "all":
                out += self.cast.values()
            elif str(n).endswith(".*"):
                out += self.cast[n[:-2]].parts
            else:
                out.append(self.get(n))
        return out

    def spot(self, at, m=None):
        """A place: [x, y], the name of a thing, {"right": id, "gap": 0.3} or {"ring": id, "turn": 0.25}."""
        if isinstance(at, (list, tuple)):
            return np.array([float(at[0]), float(at[1]), 0])
        if isinstance(at, str):
            return self.get(at).get_center()
        if "ring" in at:
            r = self.get(at["ring"]).rim
            t, d = TAU / 4 - TAU * float(at.get("turn", 0)), r.width / 2 + float(at.get("out", 0))
            return r.get_center() + np.array([d * np.cos(t), d * np.sin(t), 0])
        for k, d in (("right", RIGHT), ("left", LEFT), ("above", UP), ("below", DOWN), ("in", ORIGIN)):
            if k in at:
                o = self.get(at[k])
                if k == "in" or m is None:
                    return o.get_center()
                return m.copy().next_to(o, d, buff=float(at.get("gap", 0.35))).get_center()
        return ORIGIN

    @staticmethod
    def rim(m, d):
        """Where a ray from a thing's middle in direction d leaves it."""
        body = m[0] if isinstance(m, Actor) and m.kind in ("box", "circle", "cylinder", "file", "bubble", "code", "dot") else m
        if getattr(m, "kind", "") == "ring":
            body = m.rim
        if getattr(m, "round", False) or getattr(m, "kind", "") == "ring":
            return body.get_center() + d * body.width / 2
        k = min(body.width / 2 / max(abs(d[0]), 1e-6), body.height / 2 / max(abs(d[1]), 1e-6))
        return body.get_center() + d * k

    def ends(self, a, b):
        """Two points to join, on the edges of things or at plain places."""
        p, q = [self.get(x) if isinstance(x, str) else None for x in (a, b)]
        mid = lambda m, x: (m[0] if isinstance(m, Actor) and m.kind in ("box", "circle", "cylinder", "file", "bubble", "code") else m).get_center() if m is not None else self.spot(x)
        u, v = mid(p, a), mid(q, b)
        d = (v - u) / max(1e-6, np.linalg.norm(v - u))
        return (self.rim(p, d) if p is not None else u), (self.rim(q, -d) if q is not None else v)

    def joined(self, s):
        """An arrow or a line between two things."""
        u, v = self.ends(s["from"], s["to"])
        d = (v - u) / max(1e-6, np.linalg.norm(v - u))
        u, v, col, bend = u + d * 0.08, v - d * 0.08, COLORS.get(s.get("color"), G), float(s.get("bend", 0))
        tip = min(0.22, 0.4 * float(np.linalg.norm(v - u)))
        body = ArcBetweenPoints(u, v, angle=bend) if bend else Line(u, v)
        body.set_stroke(col, 4.5).set_fill(opacity=0)
        a = Actor()
        a.kind, a.spec, a.path = s["kind"], s, body.copy()
        if s["kind"] == "arrow":
            end = body.point_from_proportion(0.97)
            t = v - end
            head = Triangle(fill_color=col, fill_opacity=1, stroke_width=0).scale_to_fit_height(tip).rotate(angle_of_vector(t) - PI / 2)
            head.move_to(v - t / max(1e-6, np.linalg.norm(t)) * tip / 2)
            body.pointwise_become_partial(body.copy(), 0, max(0.1, 1 - tip * 0.8 / max(0.3, body.get_arc_length())))
        a.add(DashedVMobject(body, num_dashes=max(4, int(body.get_arc_length() / 0.22))) if s.get("dashed") else body)
        if s["kind"] == "arrow":
            a.add(head)
        if s.get("text"):
            n = np.array([-d[1], d[0], 0]) * (1 if d[0] >= 0 else -1)
            t = txt(s["text"], float(s.get("size", 23)), COLORS.get(s.get("color"), INK), 3.2)
            if s.get("side") == "below":
                n = -n
            a.label = t.move_to(a.path.point_from_proportion(0.5) + n * (0.16 + abs(n[0]) * t.width / 2 + abs(n[1]) * t.height / 2))
            a.add(t)
        return a

    def build(self, s):
        k = s["kind"]
        if k in LINKS:
            return self.joined(s)
        if k in ("brace", "zone"):
            box = VGroup(*[m.copy() for m in self.many(s["over"])]) if s.get("over") else Rectangle(width=float(s.get("w", 4)), height=float(s.get("h", 3))).move_to(self.spot(s.get("at", [0, 0])))
            a, col = Actor(), COLORS.get(s.get("color"), MUTED)
            a.kind, a.spec = k, s
            if k == "zone":
                r = RoundedRectangle(corner_radius=0.15, width=box.width + (0.5 if s.get("over") else 0), height=box.height + (0.5 if s.get("over") else 0)).move_to(box)
                a.add(shape(r, col, 0.05, 2))
                if s.get("text"):
                    a.label = txt(s["text"], float(s.get("size", 24)), col).next_to(r, UP, buff=0.1)
                    a.add(a.label)
            else:
                side = {"above": UP, "left": LEFT, "right": RIGHT}.get(s.get("side"), DOWN)
                b = Brace(box, side, color=col if "color" in s else G)
                a.add(b)
                if s.get("text"):
                    a.label = txt(s["text"], float(s.get("size", 26)), COLORS.get(s.get("color"), INK), 5).next_to(b, side, buff=0.12)
                    a.add(a.label)
            return a
        m = make(s)
        return m.move_to(self.spot(s.get("at", [0, 0]), m))

    def enter(self, m):
        """How a thing appears."""
        if m.kind in LINKS:
            m.path.set_stroke(opacity=0)
            return AnimationGroup(Create(m[0]), *[FadeIn(x) for x in m[1:]], lag_ratio=0.5)
        if m.kind in ("text", "title", "number"):
            return Write(m)
        if m.kind == "ring":
            return AnimationGroup(Create(m.rim), LaggedStart(*[FadeIn(p, scale=0.4) for p in m.parts], lag_ratio=0.12))
        if m.kind in ("row", "col", "grid", "tree", "code"):
            return LaggedStart(*[FadeIn(x, shift=DOWN * 0.12) for x in m], lag_ratio=min(0.15, 1.2 / len(m)))
        if m.kind == "bar":
            return AnimationGroup(GrowFromEdge(m[0], LEFT), *[FadeIn(x) for x in m[1:]])
        if m.kind == "zone":
            return Create(m)
        return FadeIn(m, scale=0.75)

    def follow(self, moved):
        """Arrows stay attached to things that move."""
        out = []
        for n, a in self.cast.items():
            if a.kind in LINKS and {str(a.spec[k]).split(".")[0] for k in ("from", "to") if isinstance(a.spec[k], str)} & moved:
                out.append(UpdateFromFunc(a, lambda x: x.become(self.joined(x.spec))))
        return out

    def act(self, d):
        """One action: animations, how long they'd like, and what to do afterwards."""
        sec = float(d.get("secs", 0))
        if "add" in d:
            anims, long = [], 0.6
            for s in listed(d["add"]):
                m = remember(self.build(s))
                self.cast[s["id"]] = m
                if isinstance(s.get("at"), dict) and ("in" in s["at"] or "ring" in s["at"]) or s.get("over_ok"):
                    self.inside.add(s["id"])
                m.set_z_index({"zone": -2, "dot": 3}.get(m.kind, 0))
                anims.append(self.enter(m))
                long = max(long, {"text": 0.9, "title": 1.2, "ring": 1.4, "tree": 1.2, "code": 1.2, "grid": 1.1, "row": 0.9, "col": 0.9}.get(m.kind, 0.6))
            last = self.cast[listed(d["add"])[-1]["id"]]
            self.idle = [f for f in [self.alive(last)] if f]
            return [LaggedStart(*anims, lag_ratio=0.25) if len(anims) > 1 else anims[0]], sec or long + 0.15 * (len(anims) - 1), []
        if "move" in d:
            names, to = listed(d["move"]), d["to"]
            places = to if isinstance(to, list) and to and isinstance(to[0], (list, dict, str)) else [to] * len(names)
            anims = []
            for n, p in zip(names, places):
                m = self.get(n)
                t = m.copy().scale(float(d.get("scale", 1)))
                t.move_to(self.spot(p, t))
                anims.append(m.animate(path_arc=float(d.get("bend", 0))).scale(float(d.get("scale", 1))).move_to(t.get_center()))
                if isinstance(p, dict) and ("in" in p or "ring" in p) or d.get("over_ok"):
                    self.inside.add(str(n))
            return anims + self.follow({str(n).split(".")[0] for n in names}), sec or 1.0, []
        if "send" in d:
            s = d["send"]
            A, B = (listed(s["from"]) if not (isinstance(s["from"], list) and isinstance(s["from"][0], (int, float))) else [s["from"]]), \
                   (listed(s["to"]) if not (isinstance(s["to"], list) and isinstance(s["to"][0], (int, float))) else [s["to"]])
            n, anims, after = max(len(A), len(B)), [], []
            for i in range(n):
                a, b, col = A[i % len(A)], B[i % len(B)], COLORS.get(s.get("color"), YELLOW_)
                if s.get("icon"):
                    p = icon(s["icon"], 0.55)
                elif s.get("text"):
                    t = txt(s["text"], float(s.get("size", 22)))
                    p = VGroup(RoundedRectangle(corner_radius=0.08, width=t.width + 0.3, height=t.height + 0.22, stroke_color=col, stroke_width=2.5,
                                                fill_color="#16181B", fill_opacity=1), t)
                else:
                    p = Dot(radius=0.14, color=col)
                u, v = self.ends(a, b)
                way = ArcBetweenPoints(u, v, angle=float(s["bend"])) if s.get("bend") else Line(u, v)
                p.move_to(u).set_z_index(5)
                anims.append(Succession(FadeIn(p, scale=0.4, run_time=0.2), MoveAlongPath(p, way, run_time=0.9, rate_func=smooth), FadeOut(p, scale=0.5, run_time=0.2)))
            return [AnimationGroup(*anims, lag_ratio=float(s.get("gap", 0)))], sec or 1.3 + 0.9 * float(s.get("gap", 0)) * (n - 1), after
        if "walk" in d:   # clockwise around a ring
            m, r = self.get(d["walk"]), self.get(d["ring"]).rim
            u, c = m.get_center() - r.get_center(), r.get_center()
            a = angle_of_vector(u)
            b = TAU / 4 - TAU * float(d["turn"])
            swing = -((a - b) % TAU) or -TAU
            rad, out = np.linalg.norm(u), m
            start = out.copy()

            def go(x, al):
                t = a + swing * al
                x.move_to(c + np.array([rad * np.cos(t), rad * np.sin(t), 0]))
            return [UpdateFromAlphaFunc(m, go)], sec or 1.4, []
        if "mark" in d:
            col = COLORS.get(d.get("color"), YELLOW_)
            return [Transform(m, painted(m.copy(), col)) for m in self.many(d["mark"])], sec or 0.6, []
        if "pulse" in d:
            ms = self.many(d["pulse"])
            return [Indicate(m, scale_factor=1.15, color=None) if False else m.animate(rate_func=there_and_back).scale(1.16) for m in ms], sec or 0.8, []
        if "dim" in d or "undim" in d or "focus" in d:
            anims = []
            if "focus" in d:
                keep = [] if d["focus"] in ("none", None) else self.many(d["focus"])
                fam = {id(x) for m in keep for x in m.get_family()}
                for n, m in self.cast.items():
                    t = faded(m.copy(), 1)
                    if keep:
                        for x, y in zip(m.get_family(), t.get_family()):
                            if id(x) not in fam:
                                f, s = getattr(x, "base", (1, 1))
                                y.set_fill(opacity=f * 0.22, family=False).set_stroke(opacity=s * 0.22, family=False)
                    anims.append(Transform(m, t))
                return anims, sec or 0.5, []
            k = 0.22 if "dim" in d else 1
            return [Transform(m, faded(m.copy(), k)) for m in self.many(d.get("dim") or d["undim"])], sec or 0.5, []
        if "hide" in d:
            names = list(self.cast) if d["hide"] == "all" else listed(d["hide"])
            keep, anims = set(listed(d.get("except", []))), []
            for n in names:
                if n in keep:
                    continue
                anims.append(FadeOut(self.get(n), scale=0.9))
                if "." not in n:
                    self.cast.pop(n)
            self.idle = []
            return anims, sec or 0.5, []
        if "set" in d:
            anims = []
            for n in listed(d["set"]):
                m = self.get(n)
                if "w" in d and m.kind == "bar":
                    t = m.copy()
                    left = t[0].get_left()
                    t[0].stretch_to_fit_width(float(d["w"])).move_to(left, aligned_edge=LEFT)
                    if hasattr(m, "value"):
                        i = m.submobjects.index(m.value)
                        new = txt(d["value"], float(m.spec.get("size", 28))) if d.get("value") is not None else t[i]
                        new.next_to(t[0], RIGHT, buff=0.18)
                        old, m.value = m.value, remember(new)
                        m.remove(old)
                        t.remove(t[i])
                        anims += [FadeOut(old, run_time=0.3), FadeIn(new)]
                        after = (lambda a=m, v=new: a.add(v))
                        anims.append(Transform(m, t))
                        return anims, sec or 1.1, [after]
                    anims.append(Transform(m, t))
                elif "text" in d:
                    old = m.label
                    body = m[0]
                    col = COLORS.get(d.get("color"), INK)
                    if old is None:
                        new = fit(d["text"], float(d.get("size", 26)), body.width - 0.12, max(0.2, body.height - 0.12), col).move_to(body)
                    else:
                        new = txt(d["text"], float(d.get("size", (m.spec or {}).get("size", 28))), col, max(2.0, old.width * 1.6))
                        if m.kind in ("box", "circle", "cylinder", "file"):
                            if new.width > body.width - 0.15:
                                new.scale_to_fit_width(body.width - 0.15)
                            if new.height > body.height - 0.12:
                                new.scale_to_fit_height(body.height - 0.12)
                        new.move_to(old)
                        m.remove(old)
                        anims.append(FadeOut(old, run_time=0.3))
                    m.label = remember(new)
                    m.add(new)
                    anims.append(FadeIn(new, scale=1.2))
            return anims, sec or 0.6, []
        if "count" in d:
            m, seen = self.get(d["count"]), {}
            a, b = m.n, float(d["to"])
            size, col, at = float(m.spec.get("size", 60)), COLORS.get(m.spec.get("color"), INK), m.label.get_center()

            def tick(x, al):
                n = round(a + (b - a) * round(al * 16) / 16)
                if seen.get("n") != n:
                    seen["n"] = n
                    x.label.become(txt(number(n, m.spec), size, col).move_to(at))
            m.n = b
            return [UpdateFromAlphaFunc(m, tick, rate_func=linear)], sec or 1.5, []
        if "merge" in d:
            s, olds = d["into"], self.many(d["merge"])
            new = remember(self.build(s))
            for n in listed(d["merge"]):
                self.cast.pop(str(n), None)
            self.cast[s["id"]] = new
            self.idle = []
            return [LaggedStart(AnimationGroup(*[o.animate.move_to(new).scale(0.3).set_opacity(0) for o in olds]), FadeIn(new, scale=0.6), lag_ratio=0.55)], \
                sec or 1.3, [lambda: self.remove(*olds)]
        if "cross" in d:
            anims = []
            for n, m in zip(listed(d["cross"]), self.many(d["cross"])):
                r = 0.32 * min(1.3, max(m.width, m.height))
                c = VGroup(*[Line([-r, -r * k, 0], [r, r * k, 0], color=RED_, stroke_width=9) for k in (1, -1)]).move_to(m[0] if isinstance(m, Actor) and len(m) else m)
                x = Actor(*c)
                x.kind, x.spec = "line", {"from": [0, 0], "to": [0, 0]}
                self.cast[f"x-{n}".replace(".", "-")] = remember(x)
                anims += [Create(c[0]), Create(c[1])]
            return anims, sec or 0.5, []
        return [], 0, []

    def alive(self, m):
        """Light running along the newest arrow while the voice goes on. Anything else rests: motion should mean something."""
        if m.kind in LINKS:
            return lambda: Succession(*[f for d in [Dot(radius=0.11, color=YELLOW_).move_to(m.path.get_start())] for f in (
                FadeIn(d, scale=0.3, run_time=0.2), MoveAlongPath(d, m.path.copy(), run_time=0.9), FadeOut(d, scale=0.3, run_time=0.2))])

    # ---- checking ---------------------------------------------------------
    def look_over(self, ln):
        """In check mode, note what overlaps or leaves the screen at the end of each line."""
        if not self.still:
            return
        where = " ".join(ln["say"].split()[:6])
        seen = {n: m for n, m in self.cast.items() if max([x.get_fill_opacity() + x.get_stroke_opacity() for x in m.family_members_with_points()] or [0]) > 0.05}
        box = lambda m: (m.get_left()[0], m.get_right()[0], m.get_bottom()[1], m.get_top()[1])
        if self.head is not None:
            seen["(heading)"] = self.head
        names = list(seen)
        for i, a in enumerate(names):
            l, r, b, t = box(seen[a])
            if l < -7.0 or r > 7.0 or b < -3.9 or t > 3.9:
                self.notes.append(f'"{where}...": {a} goes off the screen')
            for c in names[i + 1:]:
                ka, kc = getattr(seen[a], "kind", ""), getattr(seen[c], "kind", "")
                if ka in LOOSE or kc in LOOSE or {a, c} & self.inside:
                    continue
                L, R, B, T = box(seen[c])
                w, h = min(r, R) - max(l, L), min(t, T) - max(b, B)
                if w > 0.06 and h > 0.06 and w * h > 0.04 * min((r - l) * (t - b), (R - L) * (T - B)):
                    self.notes.append(f'"{where}...": {a} and {c} overlap')
        self.renderer.static_image = None
        self.renderer.update_frame(self, ignore_skipping=True)
        self.shots.append(self.camera.get_image().convert("RGB"))   # a copy: the original is wiped with the canvas


# ------------------------------------------------------------------ checks --
def faults(sc):
    """Mistakes in one stage scene that can be found by reading it."""
    out, cast = [], set()

    def known(x, where):
        for n in listed(x):
            if isinstance(n, str) and n not in ("all", "none") and n.split(".")[0] not in cast:
                out.append(f'{where}: there is no "{n}" on stage')

    for ln in (sc, *sc.get("items", [])):
        where = f'"{" ".join(ln["say"].split()[:6])}..."'
        if len(ln["say"].split()) > 22 and len(ln.get("do") or []) < 2:
            out.append(f"{where}: a long line needs at least two things to happen")
        for d in ln.get("do") or []:
            verbs = [v for v in VERBS if v in d]
            if len(verbs) != 1:
                out.append(f"{where}: an action needs exactly one verb, got {sorted(d)}")
                continue
            if d.get("on") and find_cue(ln["say"], d["on"]) is None:
                out.append(f'{where}: "{d["on"]}" is not in this line')
            v = verbs[0]
            if v == "add" or v == "merge":
                if v == "merge":
                    known(d["merge"], where)
                for s in listed(d.get("into") if v == "merge" else d["add"]):
                    if not isinstance(s, dict) or s.get("kind") not in KINDS or not s.get("id"):
                        out.append(f"{where}: a thing needs an id and a known kind: {str(s)[:80]}")
                        continue
                    if s["kind"] == "icon" and s.get("name") not in ICONS:
                        out.append(f'{where}: no icon called "{s.get("name")}"')
                    for k in ("from", "to", "over"):
                        if k in s and not (isinstance(s[k], list) and s[k] and isinstance(s[k][0], (int, float))):
                            known(s[k], where)
                    if isinstance(s.get("at"), dict):
                        known([x for k, x in s["at"].items() if isinstance(x, str)], where)
                    cast.add(s["id"])
            elif v == "send":
                for k in ("from", "to"):
                    known(d["send"].get(k, "?") if not isinstance(d["send"].get(k), list) or isinstance(d["send"][k][0], str) else [], where)
            elif v == "focus" and d["focus"] in ("none", None):
                pass
            else:
                known([str(x).replace(".*", "") for x in listed(d[v])], where)
                if v == "cross":
                    cast |= {f"x-{n}".replace(".", "-") for n in listed(d[v])}
                if v == "hide":
                    keep = set(listed(d.get("except", [])))
                    cast -= {n for n in (set(cast) if d["hide"] == "all" else set(listed(d["hide"]))) if n not in keep}
    return out
