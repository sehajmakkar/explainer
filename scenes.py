"""Draws one storyboard scene with Manim. Run by explain.py as: python scenes.py job.json

The AI model never writes code. It fills in storyboard fields, and the functions below decide how each
kind of scene looks and moves. While a line is spoken, stages() plays its drawings at set points of the
line, and `idle` keeps something meaningful moving until the line ends.
"""
import itertools
import json
import logging
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
logging.getLogger("fontTools").setLevel(logging.ERROR)

from look import *  # noqa: F403
from stage import Stage

GAP = 0.28          # silence after each spoken line, seconds
TOP_Y, BOTTOM_Y = 2.55, -3.5

CURVES = {
    "linear": lambda x: x,
    "exponential": lambda x: (np.exp(3.2 * x) - 1) / (np.exp(3.2) - 1),
    "plateau": lambda x: 0.55 * (1 - np.exp(-7 * x)),
    "sigmoid": lambda x: 1 / (1 + np.exp(-11 * (x - 0.5))),
    "bell": lambda x: np.exp(-((x - 0.5) ** 2) / 0.03),
    "decay": lambda x: np.exp(-4 * x),
    "falling": lambda x: 1 - x,
    "u_shape": lambda x: 3.4 * (x - 0.5) ** 2 + 0.12,
    "wave": lambda x: 0.5 + 0.38 * np.sin(4 * np.pi * x),
    "flat": lambda x: 0.5 + 0 * x,
}


def node(item, col, w=2.7, h=1.1, size=27, pic=0.95):
    """A thing with a name: a picture over its label, or a box if it has no picture. [0] is its outline."""
    name = item.get("icon")
    if name in ICONS:
        t = txt(item["label"], size, INK, w + 0.1)
        if t.height > 0.85 * pic:
            t.scale_to_fit_height(0.85 * pic)
        g = VGroup(icon(name, pic), t).arrange(DOWN, buff=0.2)
        edge_ = Rectangle(width=max(g.width, 1.3) + 0.25, height=g.height + 0.2, stroke_width=0, fill_opacity=0)
        return VGroup(edge_.move_to(g), g)
    r = RoundedRectangle(corner_radius=0.08, width=w, height=h, stroke_color=col, stroke_width=3,
                         fill_color=col, fill_opacity=0.14)
    t = txt(item["label"], size, INK, w - 0.3)
    if t.height > h - 0.25:
        t.scale_to_fit_height(h - 0.25)
    return VGroup(r, t.move_to(r))


def edge(n, d):
    """Where a ray from the node's center in direction d leaves its outline."""
    r = n[0]
    k = min(r.width / 2 / max(abs(d[0]), 1e-6), r.height / 2 / max(abs(d[1]), 1e-6))
    return r.get_center() + d * k


def arrow(a, b, bend=0.0):
    if bend:
        return CurvedArrow(a, b, angle=bend, color=G, stroke_width=5, tip_length=0.22)
    return Arrow(a, b, color=G, buff=0.1, stroke_width=5, tip_length=0.22, max_tip_length_to_length_ratio=0.45)


def link(p, q, bend=0.0):
    d = q[0].get_center() - p[0].get_center()
    d = d / np.linalg.norm(d)
    return arrow(edge(p, d), edge(q, -d), bend)


def mark(rows, col):
    """The filled highlight box 3Blue1Brown puts behind words."""
    return VGroup(*[BackgroundRectangle(r, color=col, fill_opacity=0.28, stroke_width=2.5, stroke_opacity=1, buff=0.08)
                    for r in rows]).set_z_index(-1)


def machine(name):
    """A slab of stacked plates: the thing that turns an input into an output."""
    plates = VGroup(*[Rectangle(width=2.9, height=1.9, fill_color=interpolate_color(ManimColor("#2E2E2E"), ManimColor("#5E5E5E"), i / 7),
                                fill_opacity=1, stroke_color="#8A8A8A", stroke_width=1).shift((RIGHT * 0.09 + DOWN * 0.07) * i)
                      for i in range(8)])
    t = txt(name, 34, INK, 2.5)
    if t.height > 1.5:
        t.scale_to_fit_height(1.5)
    return VGroup(plates, t.move_to(plates[-1])).move_to(ORIGIN)


class Board(Stage, Scene):
    job, still = None, False

    def construct(self):
        self.camera.background_color = BG
        self.sounds, self.line, self.idle = [], 0, []
        s = self.job["scene"]
        getattr(self, "draw_" + s["type"])(s)
        if self.mobjects:
            self.play(*[FadeOut(m) for m in self.mobjects], run_time=0.45)
        Path(self.job["result"]).write_text(json.dumps({"duration": self.renderer.time, "sounds": self.sounds}))

    # ---- timing ---------------------------------------------------------
    @property
    def now(self):
        return self.renderer.time

    def stages(self, *stages):
        """Speak the next line. Each stage is (when it starts, 0 to 1 of the line; seconds it takes; animations)."""
        ln = self.job["lines"][self.line]
        self.line += 1
        start, end = self.now, self.now + ln["dur"] + GAP
        self.sounds.append([start, ln["wav"], ln["text"], ln["dur"]])
        for frac, run, anims in stages:
            self.fill(start + frac * ln["dur"])
            anims = [a for a in anims if a is not None]
            if anims and end - self.now > 0.15:
                self.play(*anims, run_time=min(run, max(0.15, (end - self.now) * 0.7)))
        self.fill(end)

    def pace(self, share):
        """Writing speed that keeps up with the voice: this share of the next line."""
        return min(6.0, max(1.5, share * self.job["lines"][self.line]["dur"]))

    def speak(self, *anims, run=1.2):
        self.stages((0, run, anims))

    def fill(self, until):
        """Keep something moving until then. `idle` holds functions that each make a short animation."""
        turns = itertools.cycle(self.idle) if self.idle else None
        while turns and until - self.now > 1.3:
            self.play(next(turns)(), run_time=min(1.4, until - self.now))
            rest = min(0.35, until - self.now)
            if rest > 0.05:
                self.wait(rest)
        if until - self.now > 0.04:
            self.wait(until - self.now)

    def pulse(self, *paths, col=YELLOW_, w=7):
        """Dots travel along arrows, to show which way things flow. Light runs around anything else."""
        def make():
            moves = []
            for a in paths:
                if isinstance(a, (Arrow, CurvedArrow)):
                    way = Line(a.get_start(), a.get_end()) if isinstance(a, Arrow) else ArcBetweenPoints(a.get_start(), a.get_end(), angle=a.angle)
                    d = Dot(radius=0.13, color=col).move_to(a.get_start())
                    moves.append(Succession(FadeIn(d, scale=0.3, run_time=0.2), MoveAlongPath(d, way, run_time=0.9), FadeOut(d, scale=0.3, run_time=0.2)))
                else:
                    moves.append(ShowPassingFlash(a.copy().set_stroke(col, w + 2, 1).set_fill(opacity=0), time_width=0.6))
            return AnimationGroup(*moves)
        return make

    def nudge(self, m):
        return lambda: m.animate(rate_func=there_and_back).scale(1.14)

    def glow(self, n):
        """Attention on one node: light runs around a box, and a picture swells slightly."""
        return self.pulse(n[0], w=5) if n[0].get_stroke_width() > 0 else self.nudge(n[1][0])

    def heading(self, s):
        h = txt(s["heading"], 40, INK, 12.2)
        return (h.scale_to_fit_height(1.0) if h.height > 1.0 else h).move_to(UP * 3.2)

    # ---- things from the article itself ---------------------------------
    def draw_machine(self, s):
        h, m = self.heading(s), machine(s["machine"]).move_to([0.1, 0.35, 0])
        self.idle = [self.nudge(m)]
        self.stages((0, 0.9, [Write(h)]), (0.15, 1.0, [FadeIn(m, scale=0.85)]))
        old, log = None, VGroup()
        for i, it in enumerate(s["items"]):
            good = {"good": GREEN_, "bad": RED_}.get(it["verdict"], YELLOW_)
            a = txt(it["input"], 30, BLUE_, 3.6).move_to([-4.6, 0.35, 0])
            b = txt(it["output"], 30, good, 3.2).move_to([4.75, 0.35, 0])
            for t in (a, b):
                if t.height > 3:
                    t.scale_to_fit_height(3)
            ia = Arrow([a.get_right()[0], 0.35, 0], [m.get_left()[0], 0.35, 0], color=G, buff=0.15, stroke_width=5, tip_length=0.22)
            oa = Arrow([m.get_right()[0], 0.35, 0], [b.get_left()[0], 0.35, 0], color=G, buff=0.15, stroke_width=5, tip_length=0.22)
            tick = {"good": "check", "bad": "cross"}.get(it["verdict"])
            sign = icon(tick, 0.5).next_to(b, DOWN, buff=0.3) if tick else None
            go = []
            if old:   # the finished case shrinks into a running log below
                row = VGroup(txt(s["items"][i - 1]["input"], 20, BLUE_, 5.2), txt("—", 20, MUTED),
                             txt(s["items"][i - 1]["output"], 20, old[0], 5.2)).arrange(RIGHT, buff=0.25)
                row.move_to([0, -2.0 - 0.5 * len(log), 0])
                log.add(row)
                go = [FadeOut(old[1]), FadeIn(row, shift=DOWN * 0.4)]
            self.idle = [self.pulse(ia)]
            path = Line(a.get_right(), m.get_center())
            show = [GrowArrow(oa), FadeIn(b, shift=RIGHT * 0.6)]
            self.stages((0, 0.7, go), (0.06 if go else 0, 1.3, [Write(a)]), (0.3, 0.5, [GrowArrow(ia)]),
                        (0.4, 0.9, [a.copy().animate.move_to(m).scale(0.1).set_opacity(0), m.animate(rate_func=there_and_back).scale(1.06)]),
                        (0.52, 0.8, show), (0.64, 0.5, [Create(sign)] if sign else []),
                        (0.66, 0.01, []))
            old = (good, VGroup(a, b, ia, oa, *([sign] if sign else [])))

    def draw_example(self, s):
        h = self.heading(s)
        size = 38 if len(s["text"]) < 130 else 31 if len(s["text"]) < 260 else 26
        p = txt(s["text"], size, INK, 10.8, align="left").move_to(UP * 0.75)
        if p.height > 3.1:
            p.scale_to_fit_height(3.1)
        self.stages((0, 0.8, [Write(h)]), (0.12, self.pace(0.7), [Write(p)]))
        note = None
        for i, it in enumerate(s["items"]):
            rows, c = p.find(it["phrase"]), [YELLOW_, BLUE_, TEAL_, "#FF9A6B"][i % 4]
            n = txt(it["note"], 36, c, 10).move_to(DOWN * 2.5)
            anims, extra = [], []
            if rows:
                box = mark(rows, c)
                anims = [FadeIn(box), *[r.animate.set_color(c) for r in rows]]
                tie = Arrow([rows[-1].get_center()[0], rows[-1].get_bottom()[1], 0], n.get_top(), color=c, buff=0.18,
                            stroke_width=4, tip_length=0.2, max_tip_length_to_length_ratio=0.3)
                extra = [GrowArrow(tie)]
                self.idle = [self.pulse(*box, col=c, w=5), self.pulse(tie, col=INK)]
            else:
                self.idle = [self.nudge(n)]
            self.stages((0, 0.8, [*anims, FadeOut(note) if note else None]), (0.2, 0.9, [Write(n), *extra]))
            note = VGroup(n, *([tie] if rows else []))

    def draw_chat(self, s):
        h = self.heading(s)
        dots = VGroup(*[Dot(color=BLUE_, radius=0.09) for _ in range(3)]).arrange(RIGHT, buff=0.16)
        box = RoundedRectangle(corner_radius=0.18, width=1.3, height=0.7, stroke_color=BLUE_, stroke_width=2.5,
                               fill_color=BLUE_, fill_opacity=0.12)
        typing = VGroup(box, dots.move_to(box)).move_to([-5.6, 1.85, 0], aligned_edge=UL)
        self.idle = [lambda: LaggedStart(*[d.animate(rate_func=there_and_back).shift(UP * 0.14) for d in dots], lag_ratio=0.25)]
        self.stages((0, 0.9, [Write(h)]), (0.1, 0.5, [FadeIn(typing)]))
        first, y, shown = s["items"][0]["who"], 2.2, VGroup()
        for i, it in enumerate(s["items"]):
            left = it["who"] == first
            c = BLUE_ if left else TEAL_
            t = txt(it["text"], 29, INK, 7, align="left")
            who = txt(it["who"], 24, c, 4)
            r = RoundedRectangle(corner_radius=0.18, width=t.width + 0.6, height=t.height + 0.45, stroke_color=c,
                                 stroke_width=2.5, fill_color=c, fill_opacity=0.12)
            g = VGroup(who, VGroup(r, t.move_to(r))).arrange(DOWN, buff=0.12, aligned_edge=LEFT if left else RIGHT)
            lift = []
            if y - g.height < BOTTOM_Y:   # scroll up, like a chat window
                up = BOTTOM_Y - (y - g.height)
                lift = [m.animate.shift(UP * up) if m.get_top()[1] + up < TOP_Y + 0.1 else FadeOut(m, shift=UP * up) for m in shown]
                shown = VGroup(*[m for m in shown if m.get_top()[1] + up < TOP_Y + 0.1])
                y += up
            g.move_to([-5.6 if left else 5.6, y, 0], aligned_edge=UL if left else UR)
            y -= g.height + 0.3
            self.idle = [self.pulse(r, col=c, w=5)]
            self.stages((0, 0.6, [*lift, FadeIn(who), FadeIn(r), FadeOut(typing) if i == 0 else None]), (0.1, self.pace(0.55), [Write(t)]))
            shown.add(g)

    # ---- ideas ----------------------------------------------------------
    def opening(self, h, nodes, arrows=()):
        """While the first line is spoken, sketch empty places for what's coming, so the screen is never bare."""
        self.places = [RoundedRectangle(corner_radius=0.08, width=n[0].width, height=n[0].height, stroke_color=MUTED,
                                        stroke_width=2, stroke_opacity=0.55).move_to(n[0]) for n in nodes]
        paths = [a.copy().set_stroke(opacity=0.3) for a in arrows]
        for a in paths:
            a.tip.set_opacity(0.3)
        self.paths = VGroup(*paths)
        draw = [x for pair in itertools.zip_longest(self.places, paths) for x in pair if x is not None]
        self.idle = [self.pulse(*self.places, col=INK, w=3)] + [self.pulse(a, col=INK, w=4) for a in arrows]
        self.stages((0, 0.9, [Write(h)]), (0.2, 1.6, [LaggedStart(*[Create(m) for m in draw], lag_ratio=0.2)]))

    def draw_title(self, s):
        t = txt(s["heading"], 66, INK, 11.5)
        self.wait(0.3)
        line = Line(LEFT * t.width / 2, RIGHT * t.width / 2, color=BLUE_, stroke_width=4).next_to(t, DOWN, buff=0.4)
        self.idle = [self.pulse(line)]
        self.stages((0, 2.0, [Write(t)]), (0.3, 1.0, [Create(line)]))

    def draw_statement(self, s):
        t = txt(s["text"], 50 if len(s["text"]) < 140 else 38, INK, 10.8)
        if t.height > 5.8:
            t.scale_to_fit_height(5.8)
        hit = t.find(s.get("emphasis", ""))
        box = mark(hit, YELLOW_) if hit else None
        under = Line(LEFT * 1.5, RIGHT * 1.5, color=YELLOW_, stroke_width=4).next_to(t, DOWN, buff=0.5)
        self.idle = [self.pulse(*(box or [under]), w=6)]
        self.stages((0, 2.4, [Write(t)]), (0.45, 0.8, [FadeIn(box), *[r.animate.set_color(YELLOW_) for r in hit]] if hit else [Create(under)]))

    def steps(self, s, nodes, arrows, loop=False):
        """Shared by flow and cycle: nodes arrive one by one, and light travels the path so far."""
        for i, n in enumerate(nodes):
            into = arrows[i - 1] if i else None
            path = arrows[:i] + (arrows[-1:] if loop and i == len(nodes) - 1 else [])
            self.idle = ([self.pulse(a) for a in path] or []) + [self.glow(n)]
            grow = lambda a: [GrowArrow(a) if isinstance(a, Arrow) else Create(a)] if a is not None else []
            last = [(0.5, 0.7, grow(arrows[-1]))] if loop and i == len(nodes) - 1 else []
            self.stages((0, 0.6, grow(into)), (0.04, 0.9, [FadeIn(n, scale=0.8), FadeOut(self.places[i]),
                        nodes[i - 1].animate.fade(0.35) if i else None]), *last)
        # everything comes back, so the scene ends on the whole picture
        self.remove(self.paths)
        self.play(*[n.animate.fade(-0.538) for n in nodes[:-1]], run_time=0.4)

    def draw_flow(self, s):
        h, n = self.heading(s), len(s["items"])
        per = n if n <= 4 else (n + 1) // 2
        w = min(3.6, (12.8 - (per - 1) * 1.0) / per)
        big = n <= 3   # fewer things are drawn larger, to fill the screen
        nodes = [node(it, color(i), w, 2.2 if big else 1.7 if n == 4 else 1.4, 36 if big else 28, 1.6 if big else 1.15) for i, it in enumerate(s["items"])]
        for i, b in enumerate(nodes):
            r, c = divmod(i, per)
            x = (c - (per - 1) / 2) * (w + 1.0) * (1 if r == 0 else -1)   # second row runs back, like a snake
            b.move_to([x, -0.4 if n <= 4 else 1.0 - 2.9 * r, 0])
        arrows = [link(a, b) for a, b in zip(nodes, nodes[1:])]
        self.opening(h, nodes, arrows)
        self.steps(s, nodes, arrows)

    def draw_cycle(self, s):
        h, n = self.heading(s), len(s["items"])
        c, R = DOWN * 0.55, np.array([3.9 if n > 2 else 3.2, 2.1, 0])
        a0 = PI if n == 2 else PI / 2
        nodes = [node(it, color(i), 2.7, 1.0, 26).move_to(c + np.array([np.cos(a0 - TAU * i / n), np.sin(a0 - TAU * i / n), 0]) * R)
                 for i, it in enumerate(s["items"])]
        if n == 2:
            (l, r), up = nodes, UP * 0.35
            arrows = [arrow(l[0].get_right() + up, r[0].get_left() + up, -0.9), arrow(r[0].get_left() - up, l[0].get_right() - up, -0.9)]
        else:
            arrows = [link(nodes[i], nodes[(i + 1) % n]) for i in range(n)]
        self.opening(h, nodes, arrows)
        self.steps(s, nodes, arrows, loop=True)

    def draw_fan(self, s):
        """One thing splitting into several, and maybe coming back together."""
        h, n, end = self.heading(s), len(s["items"]), s.get("result", "").strip()
        xs = [-5.3, -2.0, 2.0, 5.4] if end else [-5.0, -1.4, 3.6, 0]
        mid, gap = -0.5, min(1.55, 5.6 / n)
        a = node({"label": s["start"], "icon": s.get("start_icon")}, BLUE_, 2.1, 1.2, 26).move_to([xs[0], mid, 0])
        b = node({"label": s["splitter"], "icon": s.get("splitter_icon")}, YELLOW_, 2.3, 1.3, 26).move_to([xs[1], mid, 0])
        arms = [node({"label": it["label"]}, color(i + 2), 2.9 if end else 4.2, min(1.05, gap - 0.25), 25)
                .move_to([xs[2], mid + ((n - 1) / 2 - i) * gap, 0]) for i, it in enumerate(s["items"])]
        z = node({"label": end}, GREEN_, 2.0, 1.2, 26).move_to([xs[3], mid, 0]) if end else None
        first = link(a, b)
        out = [arrow(b[0].get_right(), p[0].get_left()) for p in arms]
        back = [arrow(p[0].get_right(), z[0].get_left()) for p in arms] if end else []
        self.idle = [self.pulse(first), self.glow(b)]
        self.stages((0, 0.8, [Write(h)]), (0.12, 0.7, [FadeIn(a, shift=RIGHT * 0.3)]), (0.35, 0.8, [GrowArrow(first), FadeIn(b, scale=0.8)]))
        for i, p in enumerate(arms):
            lanes = range(i + 1) if s["paths"] == "all" else [i]
            self.idle = [self.pulse(first), self.pulse(*[out[k] for k in lanes]), self.pulse(*[arms[k][0] for k in lanes], w=5)]
            tail = []
            if end and i == n - 1:
                tail = [(0.5, 0.9, [*[GrowArrow(x) for x in back], FadeIn(z, scale=0.8)])]
            self.stages((0, 0.5, [GrowArrow(out[i])]), (0.04, 0.8, [FadeIn(p, shift=RIGHT * 0.3),
                        arms[i - 1].animate.fade(0.35) if i and s["paths"] == "one" else None]), *tail)
            if tail:
                self.idle.append(self.pulse(*back))
        self.play(self.pulse(*(out if s["paths"] == "all" else out[:1]))(), run_time=0.7)

    def draw_map(self, s):
        h, n = self.heading(s), len(s["items"])
        c = DOWN * 0.5
        t = txt(s["center"], 30, INK, 1.75)
        hub = VGroup(Circle(radius=1.08, color=YELLOW_, fill_color=YELLOW_, fill_opacity=0.12, stroke_width=3), t).move_to(c)
        off = 0 if n % 2 else PI / n
        nodes, links = [], []
        for i, it in enumerate(s["items"]):
            a = PI / 2 - TAU * i / n - off
            b = node(it, color(i if i < 1 else i + 1), 3.0, 1.0, 25).move_to(c + np.array([np.cos(a) * 4.6, np.sin(a) * 2.3, 0]))
            d = (b.get_center() - c) / np.linalg.norm(b.get_center() - c)
            nodes.append(b)
            links.append(Line(c + d * 1.1, edge(b, -d), color=G, stroke_width=3))
        self.idle = [self.nudge(hub)]
        self.stages((0, 0.9, [Write(h)]), (0.15, 0.8, [GrowFromCenter(hub)]))
        for i, n_ in enumerate(nodes):
            self.idle = [self.pulse(links[i]), self.glow(n_)]
            self.stages((0, 0.5, [Create(links[i])]), (0.05, 0.8, [FadeIn(n_, scale=0.8), nodes[i - 1].animate.fade(0.35) if i else None]))
        self.play(*[m.animate.fade(-0.538) for m in nodes[:-1]], run_time=0.4)

    def draw_stack(self, s):
        h, n = self.heading(s), len(s["items"])
        ht = min(1.1, (TOP_Y - BOTTOM_Y - 0.3) / n - 0.12)
        rows = [node({"label": it["label"]}, color(i), 8.4 - 0.9 * i, ht, 32) for i, it in enumerate(s["items"])]
        VGroup(*rows).arrange(UP, buff=0.12).move_to(DOWN * 0.5)   # the first item is the foundation
        self.opening(h, rows)
        for i, r in enumerate(rows):
            self.idle = [self.glow(r)]
            self.stages((0, 0.8, [FadeIn(r, shift=DOWN * 0.8), FadeOut(self.places[i]), rows[i - 1].animate.fade(0.35) if i else None]))
        self.play(*[m.animate.fade(-0.538) for m in rows[:-1]], run_time=0.4)

    def draw_points(self, s):
        h, rows = self.heading(s), VGroup()
        for i, it in enumerate(s["items"]):
            d = icon(it["icon"], 0.6) if it.get("icon") in ICONS else Dot(color=color(i), radius=0.1)
            rows.add(VGroup(d, txt(it["label"], 36, INK, 9.5, align="left")))
        rows.arrange(DOWN, buff=0.55)
        for r in rows:
            r[0].set_x(-4.6)
            r[1].next_to([-4.0, r.get_y(), 0], RIGHT, buff=0)
        rows.move_to(DOWN * 0.4)
        spots = VGroup(*[Circle(radius=0.16, stroke_color=MUTED, stroke_width=2.5).move_to(r[0]) for r in rows])
        self.idle = [self.pulse(c, col=INK, w=4) for c in spots]
        self.stages((0, 0.9, [Write(h)]), (0.2, 1.2, [LaggedStart(*[Create(c) for c in spots], lag_ratio=0.3)]))
        for k, r in enumerate(rows):
            u = Line(r[1].get_corner(DL), r[1].get_corner(DR)).shift(DOWN * 0.12)
            self.idle = [self.pulse(u, w=5), self.nudge(r[0])]
            self.stages((0, 0.6, [GrowFromCenter(r[0]), FadeOut(spots[k])]), (0.03, 1.1, [Write(r[1])]))

    def draw_compare(self, s):
        h = self.heading(s)
        lt = txt(s["left_title"], 36, BLUE_, 5.6).move_to([-3.2, 2.0, 0])
        rt = txt(s["right_title"], 36, YELLOW_, 5.6).move_to([3.2, 2.0, 0])
        rows = [(txt(it["left"], 30, INK, 5.2), txt(it["right"], 30, INK, 5.2)) for it in s["items"]]
        hs = [max(a.height, b.height) for a, b in rows]
        buff, y = min(0.75, max(0.2, (4.5 - sum(hs)) / len(hs))), 1.2
        for (a, b), hh in zip(rows, hs):
            a.move_to([-3.2, y - hh / 2, 0]), b.move_to([3.2, y - hh / 2, 0])
            y -= hh + buff
        mid = Line([0, 2.3, 0], [0, min(-1.2, y + buff - 0.2), 0], color=MUTED, stroke_width=2)
        self.idle = [self.pulse(mid, col=INK, w=4)]
        self.stages((0, 0.8, [Write(h)]), (0.15, 0.8, [Write(lt), Write(rt), Create(mid)]))
        for a, b in rows:
            ua, ub = [Line(m.get_corner(DL), m.get_corner(DR)).shift(DOWN * 0.12) for m in (a, b)]
            self.idle = [self.pulse(ua, col=BLUE_, w=5), self.pulse(ub, w=5)]
            self.stages((0, 1.0, [Write(a)]), (0.42, 1.0, [Write(b)]))

    def draw_graph(self, s):
        h = self.heading(s)
        ax = Axes(x_range=[0, 1.08, 1], y_range=[0, 1.12, 1], x_length=9, y_length=4.6, tips=True,
                  axis_config={"color": G, "stroke_width": 3, "include_ticks": False, "tip_width": 0.2, "tip_height": 0.2}
                  ).move_to(DOWN * 0.4 + LEFT * 0.7)
        xl = txt(s["x_label"], 27, G, 6).next_to(ax.x_axis, DOWN, buff=0.2)
        yl = txt(s["y_label"], 27, G, 4.4).rotate(PI / 2).next_to(ax.y_axis, LEFT, buff=0.2)
        self.stages((0, 0.8, [Write(h)]), (0.15, 1.1, [Create(ax), FadeIn(xl), FadeIn(yl)]))
        ends = []
        for i, it in enumerate(s["items"]):
            f = CURVES.get(it["shape"], CURVES["linear"])
            g = ax.plot(f, x_range=[0, 1, 0.01], color=color(i), stroke_width=6)
            t = txt(it["label"], 27, color(i), 2.5, align="left")
            y = ax.c2p(1, float(f(1.0)))[1]
            for top, bottom in sorted(ends, reverse=True):   # slide down past labels already there
                if y - t.height / 2 < top + 0.12 and y + t.height / 2 > bottom - 0.12:
                    y = bottom - 0.14 - t.height / 2
            ends.append((y + t.height / 2, y - t.height / 2))
            t.next_to([ax.c2p(1, 0)[0], y, 0], RIGHT, buff=0.3)
            self.idle = [self.pulse(g, col=INK)]
            run = min(3.5, self.job["lines"][self.line]["dur"] * 0.55)   # the curve grows as it is described
            self.stages((0, run, [Create(g, rate_func=linear)]), (0.3, 0.6, [FadeIn(t)]))

    def draw_bars(self, s):
        h, n = self.heading(s), len(s["items"])
        top = max(abs(float(i["value"])) for i in s["items"]) or 1
        hh = min(0.62, 4.6 / n - 0.2)
        self.speak(Write(h), run=0.9)
        for i, it in enumerate(s["items"]):   # sideways bars, like the probabilities in the 3b1b clip
            v, y = float(it["value"]), 1.7 - i * (hh + 0.35) - hh / 2
            r = Rectangle(width=max(0.05, 6.0 * abs(v) / top), height=hh, fill_color=interpolate_color(ManimColor(TEAL_), ManimColor(YELLOW_), i / max(1, n - 1)),
                          fill_opacity=0.9, stroke_width=0).move_to([-2.2, y, 0], aligned_edge=LEFT)
            unit = s.get("unit", "").strip()
            num = f"{v:,.10g}"
            num = f"{unit}{num}" if unit in ("$", "€", "£", "₹") else num + (unit if unit == "%" else f" {unit}" if unit else "")
            lab = txt(it["label"], 30, INK, 3.6).next_to([-2.2, y, 0], LEFT, buff=0.25)
            val = txt(num, 30, INK).next_to(r, RIGHT, buff=0.2)
            self.idle = [self.pulse(r, w=5), self.nudge(val)]
            self.stages((0, 0.5, [FadeIn(lab)]), (0.08, 1.3, [GrowFromEdge(r, LEFT)]), (0.3, 0.4, [FadeIn(val)]))

    def draw_proportion(self, s):
        h = self.heading(s)
        total = max(1, min(100, int(s["total"])))
        k = max(0, min(total, int(s["highlighted"])))
        cols = 10 if total > 20 else min(total, 5 if total <= 10 else 10)
        dots = VGroup(*[Circle(radius=0.2, fill_color=MUTED, fill_opacity=0.35, stroke_width=0)
                        for _ in range(total)]).arrange_in_grid(cols=cols, buff=0.14)
        if total <= 20:
            dots.scale(1.7)
        if dots.height > 5.2:
            dots.scale_to_fit_height(5.2)
        side = VGroup(txt(f"{k} of {total}", 64, YELLOW_), txt(s["label"], 32, INK, 4.6)).arrange(DOWN, buff=0.35)
        VGroup(dots, side).arrange(RIGHT, buff=1.2).move_to(DOWN * 0.5)
        self.idle = [self.nudge(side[0])]
        self.stages((0, 0.8, [Write(h), LaggedStart(*[FadeIn(d) for d in dots], lag_ratio=0.01)]),
                    (0.2, 2.5, [LaggedStart(*[d.animate.set_fill(YELLOW_, 1) for d in dots[:k]], lag_ratio=0.05)]), (0.5, 0.8, [Write(side)]))

    def draw_formula(self, s):
        h, f = self.heading(s), safe_formula(s["latex"]).move_to(UP * 1.1)
        self.idle = [self.nudge(f)]
        self.stages((0, 0.8, [Write(h)]), (0.12, 2.0, [Write(f)]))
        y = -0.4
        for i, it in enumerate(s["items"]):
            sym, t = safe_formula(it["symbol"], color(i), 2.4, 0.45), txt(it["meaning"], 32, INK, 7.5, align="left")
            sym.move_to([-3.6, y, 0], aligned_edge=RIGHT), t.move_to([-3.1, y, 0], aligned_edge=LEFT)
            y -= max(0.8, t.height + 0.3)
            self.idle = [self.nudge(sym)]
            self.stages((0, 0.6, [FadeIn(sym, scale=1.6)]), (0.05, 1.0, [Write(t)]))

    def draw_code(self, s):
        h, rows = self.heading(s), VGroup()
        for i, it in enumerate(s["items"]):
            c = it["code"].expandtabs(4)
            t = Text(c.strip() or " ", font=MONO, font_size=96, color=INK).scale(0.28)
            rows.add(t.move_to([(len(c) - len(c.lstrip())) * 0.2, -i * 0.74, 0], aligned_edge=LEFT))
        if rows.width > 11:
            rows.scale_to_fit_width(11)
        panel = RoundedRectangle(corner_radius=0.1, width=max(6, rows.width + 1), height=rows.height + 0.9,
                                 fill_color=PANEL, fill_opacity=1, stroke_color="#444444", stroke_width=1.5).move_to(DOWN * 0.5)
        rows.move_to(panel).align_to(panel.get_left() + RIGHT * 0.5, LEFT)
        self.stages((0, 0.8, [Write(h)]), (0.15, 0.7, [FadeIn(panel)]))
        bar = None
        for r in rows:
            b = Rectangle(width=panel.width - 0.1, height=0.6, stroke_width=0, fill_color=YELLOW_, fill_opacity=0.13).move_to([panel.get_x(), r.get_y(), 0])
            self.idle = [self.pulse(Line(r.get_corner(DL), r.get_corner(DR)).shift(DOWN * 0.1), w=4)]
            self.stages((0, 0.5, [FadeIn(b) if bar is None else bar.animate.move_to(b)]), (0.05, 1.3, [AddTextLetterByLetter(r) if len(r) < 60 else FadeIn(r)]))
            bar = bar or b


if __name__ == "__main__":
    job = json.loads(Path(sys.argv[1]).read_text())
    Board.job = job
    w, hgt, fps = job["size"]
    with tempconfig({"pixel_width": w, "pixel_height": hgt, "frame_rate": fps, "frame_height": 8.0,
                     "frame_width": 8.0 * w / hgt, "media_dir": job["media"], "output_file": job["name"],
                     "disable_caching": True, "progress_bar": "none", "verbosity": "ERROR"}):
        scene = Board()
        scene.render()
        print("MOVIE", scene.renderer.file_writer.movie_file_path)
