"""Turn an article (or a concept) into a narrated, animated explainer video. Free to run.

  ./explain https://example.com/some-article --minutes 8
  ./explain notes.pdf --minutes 5 --engine local
  ./explain --topic "How does public-key encryption work?"
  ./explain --storyboard videos/some-article/storyboard.json   # re-render after edits
"""
import argparse
import concurrent.futures as cf
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import textwrap
import threading
import time
import urllib.error
import urllib.request
import warnings
from pathlib import Path

from voice import VoiceUnavailable, narrator
from writer import words_in, write_storyboard

warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
OLLAMA = "http://127.0.0.1:11434"
SIZES = {"draft": (854, 480, 15), "normal": (1280, 720, 30), "high": (1920, 1080, 30)}


def say(msg):
    print(msg, flush=True)


def turn(stage):
    """Wait for a go from the web interface, which shares the model and the processor between videos."""
    if os.environ.get("EXPLAIN_PROGRESS"):
        print("@@" + json.dumps({"want": stage}), flush=True)
        if not sys.stdin.readline():
            sys.exit("The app was closed.")


def progress(stage, done, detail=""):
    """Machine-readable progress for the web interface."""
    if os.environ.get("EXPLAIN_PROGRESS"):
        print("@@" + json.dumps({"stage": stage, "done": round(done, 3), "detail": detail}), flush=True)


# ---------------------------------------------------------------- reading --
FURNITURE = re.compile(r"(?i)^\W*(read in app|view in browser|forwarded this email\?.*|unsubscribe|like|comment|restack|share|share this post|"
                       r"refer a friend|upgrade to paid|subscribe( now)?|sign in|work with me|\d+ messages?|page \d+( of \d+)?|\d+ ?/ ?\d+)\W*$")


def tidy(pages):
    """A PDF's text without what a printer or a newsletter adds around it: addresses, page numbers, repeated lines, buttons."""
    rows = [[l.strip() for l in p.splitlines() if l.strip()] for p in pages]
    plain = lambda l: re.sub(r"\d+", "#", l)
    on = {}
    for r in rows:
        for l in {plain(l) for l in r}:
            on[l] = on.get(l, 0) + 1
    often = max(3, len(rows) * 0.5)
    return "\n".join(l for r in rows for l in r if on[plain(l)] < often and not FURNITURE.match(l)
                     and not re.fullmatch(r"(https?://\S+)(\s+\d+/\d+)?", l) and not re.search(r"<?[\w.+-]+@[\w-]+\.[\w.]+>?", l))


def read_source(src):
    if re.match(r"https?://", src):
        import trafilatura
        page = trafilatura.fetch_url(src)
        # markdown, because the author's headings decide how the lesson is split up
        text = page and trafilatura.extract(page, include_comments=False, include_tables=True, output_format="markdown")
        text = text and re.sub(r"\*\*|__|`(?!``)", "", text)
        if not text or len(text.split()) < 80:
            sys.exit("Couldn't read that page (it may need a login, or block tools like this).\n"
                     "Open it in your browser, copy the article's text and use that instead.")
        meta = trafilatura.extract_metadata(page)
        return (meta and meta.title) or src, text
    p = Path(src).expanduser()
    if not p.exists():
        sys.exit(f"No such file: {p}")
    if p.suffix.lower() == ".pdf":
        from pypdf import PdfReader
        return re.sub(r"^Gmail - ", "", p.stem), tidy([pg.extract_text() or "" for pg in PdfReader(p).pages])
    return p.stem, p.read_text(errors="replace")


# ------------------------------------------------------------ AI engines --
class Gemini:
    name, batch, max_words, chunk_words, checks_facts = "Gemini", 99, 60000, 60000, True

    def __init__(self, key, model):
        self.key = key
        self.models = [model] if model else ["gemini-flash-latest", "gemini-3.5-flash-lite"]

    def ask(self, prompt, schema, system, calm=False):
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": schema}}
        err = ""
        for model in self.models:
            for attempt in range(3):
                req = urllib.request.Request(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    json.dumps(body).encode(), {"Content-Type": "application/json", "x-goog-api-key": self.key})
                try:
                    with urllib.request.urlopen(req, timeout=300) as r:
                        d = json.load(r)
                    parts = d["candidates"][0]["content"]["parts"]
                    return json.loads("".join(p.get("text", "") for p in parts if not p.get("thought")))
                except urllib.error.HTTPError as e:
                    err = f"{model}: HTTP {e.code} {e.read().decode(errors='replace')[:300]}"
                    if e.code in (429, 500, 503) and attempt < 2:
                        time.sleep(15 * (attempt + 1))
                        continue
                    if e.code in (400, 401, 403) and "API key" in err:
                        raise RuntimeError("Google rejected the Gemini API key. Check GEMINI_API_KEY in .env.")
                    break
                except (KeyError, IndexError, json.JSONDecodeError, OSError) as e:
                    err = f"{model}: unusable reply ({type(e).__name__})"
            say(f"   {err[:160]}")
        raise RuntimeError(f"Gemini didn't answer. Last error: {err}")

    def close(self):
        pass


class Local:
    # tested: at 9B, a fact-check pass broke more lines than it fixed, so it is off here
    name, batch, max_words, chunk_words, checks_facts = "Local model", 1, 20000, 550, False

    def __init__(self, model):
        self.model, self.proc = model or "qwen3.5:9b", None
        if not self.up():
            if not shutil.which("ollama"):
                raise RuntimeError("Ollama isn't installed. Run: brew install ollama")
            self.proc = subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _ in range(40):
                time.sleep(0.5)
                if self.up():
                    break
        with urllib.request.urlopen(OLLAMA + "/api/tags") as r:
            if self.model not in [m["name"] for m in json.load(r)["models"]]:
                self.close()
                raise RuntimeError(f"The model isn't downloaded yet. Run: ollama pull {self.model}")

    def up(self):
        try:
            return urllib.request.urlopen(OLLAMA + "/api/version", timeout=2).status == 200
        except OSError:
            return False

    def post(self, body):
        req = urllib.request.Request(OLLAMA + "/api/chat", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=1200) as r:
            return json.load(r)

    def ask(self, prompt, schema, system, calm=False):
        for attempt in range(3):
            d = self.post({"model": self.model, "stream": False, "think": False, "format": schema,
                           "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                           "options": {"num_ctx": 16384, "num_predict": 1600 if calm else 3072, "temperature": (0.2 if calm else 0.6) + 0.15 * attempt}})
            try:
                return json.loads(d["message"]["content"])
            except json.JSONDecodeError:
                say("   the model's reply was cut off, trying again")
        raise RuntimeError("The local model kept returning unusable replies.")

    def close(self):
        try:  # free the memory before rendering
            self.post({"model": self.model, "messages": [], "keep_alive": 0})
        except Exception:
            pass
        if self.proc:
            self.proc.terminate()
            self.proc.wait()   # the next video starts its own


# ------------------------------------------------------------------ voice --
class Recorder:
    """Records each part as soon as it's written. The model uses the graphics chip and the voice the processor,
    so this costs almost no extra time. make_video then finds the recordings ready."""
    def __init__(self, *voice):
        self.todo = queue.Queue()
        self.thread = threading.Thread(target=self.run, args=voice, daemon=True)
        self.thread.start()

    def run(self, *voice):
        try:
            v = narrator(*voice)
            while (scenes := self.todo.get()) is not None:
                v.record(scenes)
        except (Exception, SystemExit):
            pass   # make_video records whatever is missing, and reports the error if it happens again

    def finish(self):
        self.todo.put(None)
        self.thread.join()


# ----------------------------------------------------------------- render --
def render_scene(i, sc, lines, work, size):
    job = {"scene": sc, "lines": lines, "size": size, "name": f"s{i:03d}",
           "media": str(work / f"m{i:03d}"), "result": str(work / f"s{i:03d}.result.json")}
    jf = work / f"s{i:03d}.job.json"
    jf.write_text(json.dumps(job))
    r = subprocess.run([sys.executable, "-W", "ignore", str(HERE / "scenes.py"), str(jf)],
                       capture_output=True, text=True)
    movie = re.search(r"^MOVIE (.+)$", r.stdout, re.M)
    if r.returncode or not movie:
        return None, r.stderr[-1500:]
    out = work / f"s{i:03d}.mp4"
    shutil.move(movie.group(1), out)
    return {"file": out, **json.loads(Path(job["result"]).read_text())}, ""


def ffmpeg(*args, cwd=None):
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *map(str, args)], capture_output=True, text=True, cwd=cwd)
    if r.returncode:
        sys.exit("ffmpeg failed:\n" + r.stderr[-1500:])


def video_seconds(f):
    return float(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                                 "stream=duration", "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout)


def clock(t, sep=","):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}{sep}{ms % 1000:03d}"


def study_notes(board, chapters):
    g, at = board.get("guide") or {}, {c["name"]: clock(c["t"])[3:8] for c in chapters}
    md = [f"# {board['title']}", f"Source: {board['source']}"]
    if g:
        md += ["## The main message", g["thesis"], "## Key ideas"]
        for s in g["sections"]:
            md.append(f"### {s['name']} ({at.get(s['name'], '')})")
            for x in s["ideas"]:
                md.append(f"- **{x['idea']}** {x['why']}" + (f"\n  - *Example:* {x['example']}" if x["example"] else ""))
        if g["terms"]:
            md += ["## Terms", "\n".join(f"- **{x['term']}**: {x['meaning']}" for x in g["terms"])]
        md += ["## Check yourself", "\n".join(f"{i}. {s['check']['question']}\n   - {s['check']['answer']}"
                                              for i, s in enumerate(g["sections"], 1))]
        if g["left_out"]:
            md += ["## In the article, but not in the video", "\n".join(f"- {x}" for x in g["left_out"])]
    return "\n\n".join(md) + "\n"


def make_video(board, out, quality, voice, speed, workers):
    import numpy as np
    import soundfile as sf
    work = out / ".work"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    scenes = board["scenes"]

    say("3/4  Recording the narration")
    progress("Recording the voice", 0.62)
    board.pop("notice", None)
    tick = lambda done: progress("Recording the voice", 0.62 + 0.08 * done)
    try:
        spoken = narrator(voice, speed).record(scenes, tick)
    except VoiceUnavailable as e:   # one narrator throughout, never a mix. What Gemini did record is kept for next time
        board["notice"] = f"{e}, so this video uses Heart. To try again later, open Edit script and choose Save and redraw."
        say(f"   {board['notice']}")
        spoken = narrator("af_heart", speed).record(scenes, tick)
    (out / "storyboard.json").write_text(json.dumps(board, indent=2, ensure_ascii=False))
    say(f"4/4  Drawing {len(scenes)} scenes")
    clips, done = [None] * len(scenes), 0
    with cf.ThreadPoolExecutor(workers) as pool:
        jobs = {pool.submit(render_scene, i, s, spoken[i], work, SIZES[quality]): i for i, s in enumerate(scenes)}
        for j in cf.as_completed(jobs):
            i = jobs[j]
            clip, err = j.result()
            if not clip:  # never lose the narration over one bad drawing
                (out / "errors.log").open("a").write(f"scene {i} ({scenes[i]['type']}):\n{err}\n")
                say(f"   scene {i} ({scenes[i]['type']}) failed to draw, using plain text for it. See errors.log")
                plain = {"type": "points", "heading": scenes[i].get("heading") or board["title"],
                         "items": [{"label": t["text"][:60]} for t in spoken[i][1:]]}
                if not plain["items"]:
                    plain = {"type": "statement", "text": plain["heading"]}
                clip, err = render_scene(i, plain, spoken[i], work, SIZES[quality])
                if not clip:
                    sys.exit(err)
            clips[i] = clip
            done += 1
            progress("Drawing the scenes", 0.7 + 0.27 * done / len(scenes), f"{done} of {len(scenes)}")
            say(f"   {done}/{len(scenes)}")

    rate, t, cues, chapters = 24000, 0.0, [], []
    track = np.zeros(int((sum(video_seconds(c["file"]) for c in clips) + 1) * rate), dtype="float32")
    for n, (sc, c) in enumerate(zip(scenes, clips)):
        if not chapters or sc.get("section") != chapters[-1]["name"]:
            chapters.append({"t": round(t, 2), "name": sc.get("section") or board["title"]})
        for at, wav, text, dur in c["sounds"]:
            a, _ = sf.read(wav, dtype="float32")
            p = int((t + at) * rate)
            track[p:p + len(a)] += a[:len(track) - p]
            cues.append((t + at, t + at + dur, text, n))
        t += video_seconds(c["file"])
    (out / "timeline.json").write_text(json.dumps({"length": round(t, 2), "chapters": chapters, "lines": [
        {"t": round(a, 2), "end": round(b, 2), "text": x, "scene": n} for a, b, x, n in cues]}, ensure_ascii=False))
    (out / "notes.md").write_text(study_notes(board, chapters))
    sf.write(work / "voice.wav", track[:int(t * rate)], rate)

    srt, n = [], 1
    for a, b, text, _ in cues:  # split long lines into readable captions, timed by length
        rows = -(-len(text) // 80)   # even lengths, so no caption is a single leftover word
        bits = textwrap.wrap(text, max(20, len(text) // rows + 10)) or [text]
        size = sum(map(len, bits))
        for bit in bits:
            e = a + (b - a) * len(bit) / size
            b, a0 = b, a
            srt.append(f"{n}\n{clock(a0)} --> {clock(e)}\n{bit}\n")
            b, a, size = b, e, size - len(bit)
            n += 1
    (out / "captions.srt").write_text("\n".join(srt))
    (work / "list.txt").write_text("".join(f"file '{c['file'].name}'\n" for c in clips))
    ffmpeg("-f", "concat", "-safe", "0", "-i", "list.txt", "-i", "voice.wav", "-i", "../captions.srt",
           "-map", "0:v", "-map", "1:a", "-map", "2", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
           "-af", "loudnorm=I=-16:TP=-1.5", "-ar", "48000", "-c:s", "mov_text", "-metadata:s:s:0", "language=eng",
           "-metadata", f"title={board['title']}", "-movflags", "+faststart", "../video.mp4", cwd=work)
    shutil.rmtree(work, ignore_errors=True)
    ffmpeg("-ss", t * 0.3, "-i", out / "video.mp4", "-frames:v", "1", "-vf", "scale=640:-2", out / "thumb.jpg")
    return t


# ------------------------------------------------------------------- main --
def load_env():
    f = HERE / ".env"
    if f.exists():
        for l in f.read_text().splitlines():
            if "=" in l and not l.lstrip().startswith("#"):
                k, v = l.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip("'\""))


def pick_engine(choice, model):
    if choice == "claude":
        from director import Claude
        return Claude(model)
    key = os.environ.get("GEMINI_API_KEY", "")
    if choice == "gemini" and not key:
        sys.exit("No Gemini key found. Add GEMINI_API_KEY=... to the .env file, or use --engine local.")
    if choice == "gemini" or (choice == "auto" and key):
        return Gemini(key, model)
    return Local(model)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", nargs="?", help="article link, or a .txt, .md or .pdf file")
    ap.add_argument("--topic", help="explain a concept instead of an article")
    ap.add_argument("--read", metavar="SOURCE", help="print an article's text and stop")
    ap.add_argument("--storyboard", help="re-render an existing storyboard.json")
    ap.add_argument("--minutes", type=float, help="leave out to let the article decide")
    ap.add_argument("--engine", choices=["auto", "claude", "gemini", "local"], default="auto",
                    help="auto uses Gemini if there's a key, otherwise the local model. claude uses your Claude plan through Claude Code")
    ap.add_argument("--model", help="opus or sonnet for Claude, or a specific Gemini or Ollama model")
    ap.add_argument("--quick", action="store_true", help="faster to make, covers only the most important ideas")
    ap.add_argument("--quality", choices=SIZES, default="normal")
    ap.add_argument("--voice", help="af_heart (default), am_michael, bf_emma, bm_george, or gemini:NAME such as gemini:Achird")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--workers", type=int, default=3, help="scenes to draw at once")
    ap.add_argument("--script-only", action="store_true", help="write the storyboard and stop")
    a = ap.parse_args()
    if a.read:
        return print("\n\n".join(read_source(a.read)))
    if sum(map(bool, (a.source, a.topic, a.storyboard))) != 1:
        ap.error("give one of: an article, --topic, or --storyboard")
    if a.minutes is not None and not 1 <= a.minutes <= 20:
        ap.error("--minutes must be between 1 and 20")
    load_env()
    if os.environ.get("EXPLAIN_PROGRESS"):
        os.nice(10)   # in the background, whatever the person is doing goes first
    t0 = time.time()

    if a.storyboard:
        f = Path(a.storyboard).resolve()
        board, out = json.loads(f.read_text()), f.parent
    else:
        say("1/4  Reading")
        progress("Reading the article", 0.02)
        title, text = (a.topic, "") if a.topic else read_source(a.source)
        if not a.topic:
            say(f"   {title} ({len(text.split()):,} words)")
        if os.environ.get("EXPLAIN_PROGRESS"):
            print("@@" + json.dumps({"title": title}), flush=True)
        gemini = a.engine == "gemini" or (a.engine == "auto" and os.environ.get("GEMINI_API_KEY"))
        turn("claude" if a.engine == "claude" else "gemini" if gemini else "local")
        try:
            ai = pick_engine(a.engine, a.model)
            say(f"2/4  Writing the script ({ai.name})")
            recorder = None if a.script_only or ai.name == "Claude" else Recorder(a.voice or "af_heart", a.speed, 2)
            try:
                if ai.name == "Claude":
                    from director import direct
                    board = direct(ai, title, text, a.minutes, a.topic, a.quick, say, progress)
                else:
                    board = write_storyboard(ai, title, text, a.minutes, a.topic, say, progress, a.quick, recorder.todo.put if recorder else None)
            finally:
                ai.close()
        except RuntimeError as e:
            sys.exit(f"\n{e}")
        slug = re.sub(r"[^a-z0-9]+", "-", board["title"].lower()).strip("-")[:60] or "video"
        out, n = HERE / "videos" / slug, 2
        while True:   # never overwrite an earlier video
            try:
                out.mkdir(parents=True)
                break
            except FileExistsError:
                out, n = HERE / "videos" / f"{slug}-{n}", n + 1
        if re.match(r"https?://", a.source or ""):
            board["link"] = a.source
        (out / "storyboard.json").write_text(json.dumps(board, indent=2, ensure_ascii=False))
        say(f"   {words_in(board['scenes']):,} spoken words in {time.time() - t0:.0f}s")
    if a.script_only:
        return say(f"Storyboard: {out / 'storyboard.json'}")
    voice = a.voice or board.get("voice", "af_heart")
    if board.get("voice") != voice:   # remembered, so re-rendering keeps the same narrator
        board["voice"] = voice
        (out / "storyboard.json").write_text(json.dumps(board, indent=2, ensure_ascii=False))
    if os.environ.get("EXPLAIN_PROGRESS"):
        print("@@" + json.dumps({"board": out.name}), flush=True)
    if not a.storyboard and recorder:
        progress("Recording the voice", 0.62)
        recorder.finish()
    turn("draw")
    secs = make_video(board, out, a.quality, voice, a.speed, a.workers)
    if os.environ.get("EXPLAIN_PROGRESS"):
        print("@@" + json.dumps({"finished": out.name}), flush=True)
    say(f"\nDone in {(time.time() - t0) / 60:.1f} min. Video length {int(secs // 60)}:{int(secs % 60):02d}\n{out / 'video.mp4'}")


if __name__ == "__main__":
    main()
