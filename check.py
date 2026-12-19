"""Check a storyboard before making the video: python check.py storyboard.json

Prints the mistakes it finds, and writes check.jpg next to the storyboard: the picture at the end of every spoken line,
in order. Nothing is recorded and no AI is used, so it's free and takes seconds.
"""
import concurrent.futures as cf
import json
import sys
from pathlib import Path


def draw(job):
    """One scene, without animation: the picture after each line, and anything that overlaps or leaves the screen."""
    n, sc = job
    from scenes import Board
    from look import tempconfig
    from writer import lines_of
    Board.job = {"scene": sc, "result": "/dev/null", "lines": [{"dur": max(1, len(l.split()) * 0.38), "wav": "", "text": l} for l in lines_of(sc)]}
    Board.still = True
    with tempconfig({"pixel_width": 640, "pixel_height": 360, "frame_rate": 5, "frame_height": 8.0, "frame_width": 8.0 * 16 / 9,
                     "dry_run": True, "disable_caching": True, "progress_bar": "none", "verbosity": "ERROR"}):
        s = Board()
        s.shots, s.notes = [], []
        s.renderer._original_skipping_status = s.renderer.skip_animations = True
        try:
            s.render()
        except Exception as e:
            line = getattr(s, "line", 0)
            s.notes.append(f"failed to draw at line {line}: {type(e).__name__}: {e}")
    return n, s.notes, s.shots


def basics(board):
    """Problems with the script itself."""
    from writer import lines_of, words_in
    out, scenes = [], board["scenes"]
    opening = len(scenes[0]["say"].split())
    if opening > 24:
        out.append(f"the opening line is {opening} words. Keep it under 24, about 8 seconds")
    if not 100 <= words_in(scenes) <= 3000:
        out.append(f"{words_in(scenes)} spoken words is an unusual length")
    said = {}
    for n, sc in enumerate(scenes):
        for l in lines_of(sc):
            if len(l.split()) > 45:
                out.append(f'scene {n}: split this {len(l.split())}-word line: "{l[:50]}..."')
            if not l.strip():
                out.append(f"scene {n}: an empty line")
            if l.lower() in said:
                out.append(f'scenes {said[l.lower()]} and {n} say the same line: "{l[:50]}..."')
            said[l.lower()] = n
    return out


def check(board, sheet=None):
    from stage import faults
    from writer import words_in
    out = basics(board)
    stages = [(n, s) for n, s in enumerate(board["scenes"]) if s["type"] == "stage"]
    bad = {n: faults(s) for n, s in stages}
    out += [f"scene {n}: {x}" for n, xs in bad.items() for x in xs]
    good = [(n, s) for n, s in stages if not bad[n]]
    with cf.ProcessPoolExecutor(3) as pool:
        drawn = sorted(pool.map(draw, good), key=lambda d: d[0])
    out += [f"scene {n}: {x}" for n, notes, _ in drawn for x in dict.fromkeys(notes)]
    if sheet and drawn:
        from PIL import Image, ImageDraw
        pics = [(f"{n}.{k}", p) for n, _, shots in drawn for k, p in enumerate(shots)]
        cols = 4
        for page in range(0, len(pics), 24):
            part = pics[page:page + 24]
            rows = -(-len(part) // cols)
            im = Image.new("RGB", (cols * 644, rows * 364), "#555555")
            for i, (name, p) in enumerate(part):
                im.paste(p, (i % cols * 644, i // cols * 364))
                ImageDraw.Draw(im).text((i % cols * 644 + 6, i // cols * 364 + 344), name, fill="#FF9A6B")
            im.save(sheet.with_name(f"check{page // 24 + 1}.jpg"), quality=88)
    return out, words_in(board["scenes"])


if __name__ == "__main__":
    if sys.argv[1:] == ["--icons"]:
        from look import ICONS
        sys.exit(print(", ".join(ICONS)))
    f = Path(sys.argv[1]).resolve()
    notes, words = check(json.loads(f.read_text()), f)
    print("\n".join(notes) or "No mistakes found.")
    print(f"{words} words, about {words / 150:.1f} minutes. Pictures: {f.parent}/check1.jpg")
