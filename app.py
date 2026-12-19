"""The web interface. Run ./app (or double-click Explainer.command); it opens in your browser.

Runs only on this computer. Each video is made by its own explain.py process, up to ACTIVE at once.
Before a heavy stage, that process asks for a turn (see SLOTS) and waits until it gets one. So one article can
be written while another is drawn, and the oldest video always goes first.
"""
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from director import SIGN_IN, signed_in
from voice import GEMINI, KOKORO

HERE = Path(__file__).resolve().parent
VIDEOS, INBOX, ENV = HERE / "videos", HERE / ".cache/inbox", HERE / ".env"
PORT = int(os.environ.get("PORT", 8765))
VOICES = {**GEMINI, **KOKORO}
MAX_BODY = 60 * 1024 * 1024
QUEUE = HERE / ".cache/queue.json"
ACTIVE = 3                                       # videos in progress at once; the rest wait
SLOTS = {"local": 1, "gemini": 3, "claude": 2, "draw": 1}     # how many may be in each heavy stage at once
IN_LINE = {"local": "Waiting for the AI to be free", "gemini": "Waiting for the AI to be free",
           "claude": "Waiting for Claude to be free", "draw": "Script written, waiting to be drawn"}
lock = threading.RLock()
jobs = []                    # oldest first. state: waiting, working, done or failed


def gemini_key():
    if os.environ.get("GEMINI_API_KEY"):
        return True
    return ENV.exists() and bool(re.search(r"^GEMINI_API_KEY=\s*\S+", ENV.read_text(), re.M))


def read_json(p, default=None):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return default


def library():
    out = []
    for d in VIDEOS.glob("*/"):
        if (d / "video.mp4").exists() and (b := read_json(d / "storyboard.json")):
            out.append({"id": d.name, "title": b["title"], "source": b.get("link") or b.get("source", ""),
                        "length": (read_json(d / "timeline.json") or {}).get("length"), "made": (d / "video.mp4").stat().st_mtime})
    return sorted(out, key=lambda v: -v["made"])


def add(title, args, board=None):
    with lock:
        jobs.append({"id": secrets.token_hex(4), "title": title, "args": args, "board": board, "state": "waiting"})
        advance()


def find(id_):
    return next((j for j in jobs if j["id"] == id_), None)


def busy():
    return any(j["state"] in ("waiting", "working") for j in jobs)


def advance():
    """Start waiting videos and hand out turns. Called after every change, with the lock held."""
    for j in jobs:
        if j["state"] == "waiting" and sum(x["state"] == "working" for x in jobs) < ACTIVE:
            launch(j)
    for j in jobs:
        want = j.get("want")
        if want and sum(x.get("slot") == want for x in jobs) < SLOTS[want]:
            j.update(want=None, slot=want)
            try:
                j["proc"].stdin.write("go\n")
                j["proc"].stdin.flush()
            except OSError:
                pass   # it has just ended; follow() tidies up
    QUEUE.parent.mkdir(exist_ok=True)
    keep = [{k: j.get(k) for k in ("title", "args", "board")} for j in jobs if j["state"] != "done"]
    tmp = QUEUE.with_suffix(".tmp")
    tmp.write_text(json.dumps(keep))
    tmp.replace(QUEUE)


def launch(j):
    # a script that's already written only needs drawing
    f = VIDEOS / (j["board"] or "-") / "storyboard.json"
    args = ["--storyboard", str(f)] if f.exists() else j["args"]
    j.update(state="working", stage="Starting", done=0, detail="", error="", want=None, slot=None, finished=None)
    j["proc"] = subprocess.Popen([sys.executable, "-W", "ignore", str(HERE / "explain.py"), *args], cwd=HERE, text=True,
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
                                 env={**os.environ, "EXPLAIN_PROGRESS": "1"})
    if shutil.which("caffeinate"):   # keep the Mac awake until this video is done
        subprocess.Popen(["caffeinate", "-i", "-w", str(j["proc"].pid)])
    threading.Thread(target=follow, args=(j, j["proc"]), daemon=True).start()


def follow(j, p):
    tail = []
    for line in p.stdout:
        if line.startswith("@@"):
            with lock:
                d = json.loads(line[2:])
                j.update(d)
                if d.get("want"):
                    j.update(slot=None)
                    advance()
                    if j["want"]:
                        j.update(stage=IN_LINE[j["want"]], detail="")
                elif d.get("board"):
                    advance()
        elif line.strip() and not re.match(r"\d/4 ", line):
            tail = (tail + [line.strip()])[-6:]
    p.wait()
    end(p)   # nothing it started, such as the model, may outlive its turn
    with lock:
        ok = p.returncode == 0 and j.get("finished")
        j.update(want=None, slot=None, state="done" if ok else "failed")
        if not ok:
            j["error"] = "\n".join(tail[-3:]) or "It stopped without saying why."
        advance()


def end(p):
    """Stop a video's process and everything it started."""
    for sig, tries in ((signal.SIGTERM, 40), (signal.SIGKILL, 10)):
        try:
            os.killpg(p.pid, sig)
            for _ in range(tries):
                p.poll()
                time.sleep(0.1)
                os.killpg(p.pid, 0)
        except (ProcessLookupError, PermissionError):
            return


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def reply(self, data, code=200, kind="application/json"):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        """Only this computer's own browser page may talk to the server."""
        return self.headers.get("Host") in (f"localhost:{PORT}", f"127.0.0.1:{PORT}")

    def folder(self, name):
        d = VIDEOS / name
        return d if re.fullmatch(r"[a-z0-9-]+", name) and (d / "storyboard.json").exists() else None

    def do_GET(self):
        if not self.local():
            return self.reply({"error": "Not allowed"}, 403)
        path = urllib.parse.unquote(urllib.parse.urlparse(self.path).path)
        parts = path.strip("/").split("/")
        if path == "/":
            return self.reply((HERE / "app.html").read_bytes(), kind="text/html; charset=utf-8")
        if path == "/font.ttf":
            f = HERE / ".cache/ExplainerSerif.ttf"
            return self.reply(f.read_bytes(), kind="font/ttf") if f.exists() else self.reply({}, 404)
        if path == "/api/state":
            with lock:
                shown = [{k: j.get(k) for k in ("id", "title", "state", "stage", "done", "detail", "error", "finished")} for j in jobs]
            return self.reply({"jobs": shown, "busy": busy(), "videos": library(), "gemini": gemini_key(), "voices": VOICES})
        if parts[0] == "api" and len(parts) == 3 and parts[1] == "video" and (d := self.folder(parts[2])):
            return self.reply({"board": read_json(d / "storyboard.json"), "timeline": read_json(d / "timeline.json")})
        if parts[0] == "media" and len(parts) == 3 and (d := self.folder(parts[1])):
            if parts[2] == "captions.vtt" and (d / "captions.srt").exists():
                srt = (d / "captions.srt").read_text()
                return self.reply(("WEBVTT\n\n" + re.sub(r"(\d\d:\d\d),(\d{3})", r"\1.\2", srt)).encode(), kind="text/vtt; charset=utf-8")
            kinds = {"video.mp4": "video/mp4", "thumb.jpg": "image/jpeg", "notes.md": "text/markdown; charset=utf-8"}
            if parts[2] in kinds and (d / parts[2]).exists():
                return self.send_file(d / parts[2], kinds[parts[2]])
        self.reply({"error": "Not found"}, 404)

    def send_file(self, f, kind):
        """With byte ranges, which browsers need to jump around in a video."""
        size = f.stat().st_size
        a, b, m = 0, size - 1, re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if m and (m[1] or m[2]):
            a, b = (int(m[1]), min(int(m[2] or b), b)) if m[1] else (max(0, size - int(m[2])), b)
            if a > b:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                return self.end_headers()
        self.send_response(206 if m else 200)
        self.send_header("Content-Type", kind)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(b - a + 1))
        self.send_header("Cache-Control", "no-cache")
        if m:
            self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
        self.end_headers()
        try:
            with f.open("rb") as fh:
                fh.seek(a)
                left = b - a + 1
                while left > 0 and (chunk := fh.read(min(262144, left))):
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        # other websites can't send this header here without permission, which this server never gives
        if not self.local() or self.headers.get("X-Explainer") != "1" or size > MAX_BODY:
            self.close_connection = True
            return self.reply({"error": "Not allowed"}, 403)
        raw = self.rfile.read(size)
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/upload":
            name = re.sub(r"[^\w .-]", "", urllib.parse.unquote(self.headers.get("X-Name", "file"))).strip(". ")[-100:]
            if Path(name).suffix.lower() not in (".pdf", ".txt", ".md"):
                return self.reply({"error": "Only PDF, TXT and MD files work."}, 400)
            return self.reply({"file": self.keep(name, raw), "name": name})
        try:
            d = json.loads(raw or b"{}")
            return getattr(self, "post_" + path.removeprefix("/api/"), lambda _: self.reply({"error": "Not found"}, 404))(d)
        except (ValueError, KeyError, TypeError) as e:
            return self.reply({"error": f"Bad request: {e}"}, 400)

    def keep(self, name, raw):
        """Each file gets its own folder, so two with the same name can wait in line together."""
        box = INBOX / secrets.token_hex(6)
        box.mkdir(parents=True)
        (box / name).write_bytes(raw)
        return f"{box.name}/{name}"

    def post_make(self, d):
        engine, voice, quality = d.get("engine"), d.get("voice"), d.get("quality")
        if (engine == "gemini" or voice in GEMINI) and not gemini_key():
            return self.reply({"error": "Add your Gemini key first."}, 400)
        if engine not in ("local", "gemini", "claude-opus", "claude-sonnet") or voice not in VOICES or quality not in ("draft", "normal", "high"):
            return self.reply({"error": "Unknown option"}, 400)
        engine, _, model = engine.partition("-")
        if model and not signed_in():
            return self.reply({"error": SIGN_IN}, 400)
        args = ["--engine", engine, *(["--model", model] if model else []), "--voice", voice, "--quality", quality]
        if d.get("quick"):
            args.append("--quick")
        if d.get("minutes"):
            args += ["--minutes", str(float(d["minutes"]))]
        todo = []
        for name in d.get("files", []):
            f = (INBOX / str(name)).resolve()
            if INBOX.resolve() not in f.parents or not f.is_file():
                return self.reply({"error": "A file didn't upload. Add it again."}, 400)
            todo.append((f.stem, str(f)))
        value = str(d.get("text", "")).strip()
        rows = [l.strip() for l in value.splitlines() if l.strip()]
        if rows and all(re.fullmatch(r"https?://\S+", l) for l in rows):   # one video for each link
            todo += [(l, l) for l in dict.fromkeys(rows)]
        elif len(rows) == 1 and len(value.split()) <= 40:
            todo.append((value, f"--topic={value}"))
        elif rows:
            first = next((l for l in rows if len(l.split()) > 1 and not re.match(r"(?i)\W*(table of contents|skip to|sign in|\d+ min)", l)), "Pasted text")
            title = re.sub(r"[^\w ,'-]", "", first).strip()[:70] or "Pasted text"
            todo.append((title, str(INBOX / self.keep(f"{title}.txt", value.encode()))))
        if not todo:
            return self.reply({"error": "Nothing to explain yet."}, 400)
        for title, source in todo:
            add(title, [*args, source])
        return self.reply({"added": len(todo)})

    def post_script(self, d):
        """Save edited narration, or another voice, and draw the video again."""
        folder = self.folder(d["id"])
        if not folder:
            return self.reply({"error": "Not found"}, 404)
        if any(j["board"] == folder.name and j["state"] in ("waiting", "working") for j in jobs):
            return self.reply({"error": "This video is already being redrawn."}, 409)
        f = folder / "storyboard.json"
        b = read_json(f)
        for e in d["edits"]:
            s = b["scenes"][int(e["scene"])]
            t = s if e["item"] is None else s["items"][int(e["item"])]
            if str(e["say"]).strip():
                t["say"] = str(e["say"]).strip()
        if d.get("voice") in VOICES:
            b["voice"] = d["voice"]
        f.write_text(json.dumps(b, indent=2, ensure_ascii=False))
        add(b["title"], [], folder.name)
        return self.reply({"ok": True})

    def post_remove(self, d):
        """Stop a video, or clear a finished one from the list."""
        with lock:
            j = find(d["id"])
            if j:
                jobs.remove(j)
                advance()
        if j and j["state"] == "working":
            end(j["proc"])
        return self.reply({"ok": True})

    def post_retry(self, d):
        with lock:
            j = find(d["id"])
            if j and j["state"] == "failed":
                j["state"] = "waiting"
                advance()
        return self.reply({"ok": True})

    def post_key(self, d):
        key = str(d["key"]).strip()
        if not re.fullmatch(r"[\w.-]{20,200}", key):
            return self.reply({"error": "That doesn't look like a Gemini key."}, 400)
        rest = [l for l in (ENV.read_text().splitlines() if ENV.exists() else []) if not l.startswith("GEMINI_API_KEY=")]
        ENV.touch(mode=0o600, exist_ok=True)
        ENV.chmod(0o600)
        ENV.write_text("\n".join([*rest, f"GEMINI_API_KEY={key}"]) + "\n")
        return self.reply({"ok": True})


def main():
    url = f"http://localhost:{PORT}"
    quiet = "--no-open" in sys.argv
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        print(f"Already running at {url}")
        return quiet or webbrowser.open(url)
    print(f"Explainer is running at {url}\nKeep this window open while you use it. Press Control-C to quit.")
    if not quiet:
        threading.Timer(0.5, webbrowser.open, [url]).start()
    signal.signal(signal.SIGTERM, signal.default_int_handler)   # the Mac app quits this way; stop the videos too
    for j in read_json(QUEUE, []):   # pick up what was unfinished last time
        add(j["title"], j["args"], j["board"])
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        lock.acquire()   # kept, so the saved queue stays as it is and nothing new starts
        for j in jobs:
            if j["state"] == "working":
                end(j["proc"])


if __name__ == "__main__":
    main()
