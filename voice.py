"""Narration. Kokoro runs on this Mac; Gemini's voices run at Google and sound like someone explaining.

Both turn scenes into recordings with record(scenes): for each scene, one {text, wav, dur} per spoken line.
"""
import base64
import hashlib
import io
import json
import os
import re
import time
import urllib.error
import urllib.request
from itertools import groupby
from pathlib import Path

import numpy as np

from writer import lines_of

HERE = Path(__file__).resolve().parent
CACHE = HERE / ".cache/voice"
KOKORO = {"af_heart": "Heart (US, warm)", "am_michael": "Michael (US)", "bf_emma": "Emma (UK)", "bm_george": "George (UK)"}
GEMINI = {"gemini:Achird": "Achird (friendly)", "gemini:Sulafat": "Sulafat (warm)",
          "gemini:Sadaltager": "Sadaltager (knowledgeable)", "gemini:Puck": "Puck (upbeat)"}
MODEL = "gemini-3.8-flash-tts"
# Google advises one short style, kept the same throughout. Long ones make the voice drift.
STYLE = "a warm, curious teacher explaining an idea to a friend, conversational and unhurried"


class VoiceUnavailable(RuntimeError):
    pass


def spoken(text):
    return re.sub(r"[*_`#$\\<>|]", "", text).replace("—", ", ").strip()


def save(f, audio, rate):
    import soundfile as sf
    part = f.with_name(f"{os.getpid()}-{f.name}")   # another video may be recording too
    sf.write(part, audio, rate)
    part.replace(f)


def take(text, f):
    import soundfile as sf
    return {"text": text, "wav": str(f), "dur": sf.info(str(f)).duration}


class Kokoro:
    def __init__(self, voice, speed=1.0, threads=4):
        import onnxruntime as ort
        import kokoro_onnx
        o = ort.SessionOptions()
        o.intra_op_num_threads = threads   # by default it takes every fast core and the Mac lags
        o.add_session_config_entry("session.intra_op.allow_spinning", "0")
        net = ort.InferenceSession(str(HERE / "models/kokoro-v1.0.onnx"), o, providers=["CPUExecutionProvider"])
        self.k = kokoro_onnx.Kokoro.from_session(net, str(HERE / "models/voices-v1.0.bin"))
        if voice not in self.k.get_voices():
            raise SystemExit(f"Unknown voice '{voice}'. Options: {', '.join(v for v in self.k.get_voices() if v[0] in 'ab')}")
        self.voice, self.speed = voice, speed
        CACHE.mkdir(parents=True, exist_ok=True)

    def line(self, text):
        say = spoken(text)
        f = CACHE / (hashlib.sha1(f"{self.voice}{self.speed}{say}".encode()).hexdigest()[:16] + ".wav")
        if not f.exists():
            save(f, *self.k.create(say, voice=self.voice, speed=self.speed, lang="en-gb" if self.voice[0] == "b" else "en-us"))
        return take(text, f)

    def record(self, scenes, tick=lambda done: None):
        out = []
        for s in scenes:
            out.append([self.line(l) for l in lines_of(s)])
            tick(len(out) / len(scenes))
        return out


# ----------------------------------------------------------------- Gemini --
def quiet_gaps(audio, rate):
    """Silences between sentences, as (start, end) in seconds."""
    n = rate // 100
    loud = np.sqrt(np.mean(audio[:len(audio) // n * n].reshape(-1, n) ** 2, axis=1))
    still = loud < max(0.0015, np.percentile(loud, 95) * 0.04)
    gaps, t = [], 0
    for on, run in groupby(still):
        size = len(list(run))
        if on and size >= 12 and t > 0 and t + size < len(still):
            gaps.append((t / 100, (t + size) / 100))
        t += size
    return gaps, still


def split(audio, rate, lines):
    """Cut one recording into its lines. None if it doesn't fit the text."""
    got = spans(audio, rate, lines)
    return got and [audio[max(0, int((a - 0.06) * rate)):int((b + 0.1) * rate)] for a, b in got]


def spans(audio, rate, lines):
    """When each piece of text is spoken, as (start, end) in seconds. None if the recording doesn't fit the text.

    Pauses come at punctuation, so this pairs the pauses with the punctuation in order, choosing the pairing where
    each stretch of speech lasts about as long as its words should. Every line's end must get a pause."""
    gaps, still = quiet_gaps(audio, rate)
    if len(gaps) < len(lines) - 1:
        return None
    talk = np.flatnonzero(~still) / 100
    said = np.concatenate([[0], np.cumsum(~still) / 100])      # seconds of speech so far
    marks, size = [], 0                                        # (letters so far, kind of punctuation)
    for n, l in enumerate(lines):
        for m in re.finditer(r"[.!?:;,](?=\s)", l):
            marks.append((size + m.end(), "," if m[0] == "," else "."))
        size += len(l) + 1
        marks.append((size, "line" if n < len(lines) - 1 else "end"))
    pace = said[-1] / size
    skip = {",": 0.1, ".": 1.5, "line": 1e6}                   # cost of finding no pause there
    G = [(said[int(a * 100)], b - a) for a, b in gaps] + [(said[-1], 0)]
    quiet = np.concatenate([[0], np.cumsum([min(w, 1) * 4 for _, w in G])])   # cost of pauses without punctuation
    best = {(-1, -1): (0.0, None)}
    for p, (letters, kind) in enumerate(marks):
        for g in [len(G) - 1] if kind == "end" else range(len(G) - 1):
            top, missed = None, 0.0
            for q in range(p - 1, max(-2, p - 12), -1):
                for h in range(-1 if q < 0 else max(0, g - 12), 0 if q < 0 else g):
                    if (q, h) in best:
                        want = (letters - (marks[q][0] if q >= 0 else 0)) * pace
                        off = (G[g][0] - (G[h][0] if h >= 0 else 0) - want) / (0.12 + 0.13 * want)
                        c = best[q, h][0] + off * off + missed + quiet[g] - quiet[h + 1]
                        if top is None or c < top[0]:
                            top = (c, (q, h))
                if q >= 0:
                    missed += skip[marks[q][1]]
            if top and top[0] < 1e5:
                best[p, g] = (top[0] - (5 * min(G[g][1], 1) if kind == "line" else 0), top[1])
    at = (len(marks) - 1, len(G) - 1)
    if at not in best or best[at][0] > 6 * len(marks):
        return None
    cuts = []
    while at != (-1, -1):
        if marks[at[0]][1] == "line":
            cuts.append(gaps[at[1]])
        at = best[at][1]
    starts = [talk[0]] + [b for _, b in reversed(cuts)]
    stops = [a for a, _ in reversed(cuts)] + [talk[-1]]
    return list(zip(starts, stops))


class Gemini:
    """Records a whole section at a time, so it flows like one explanation, then cuts it into lines for the drawings."""
    def __init__(self, voice, key):
        if not key:
            raise VoiceUnavailable("There's no Gemini key yet")
        self.voice, self.key = voice.split(":")[1], key
        CACHE.mkdir(parents=True, exist_ok=True)

    def ask(self, text):
        import soundfile as sf
        body = {"model": MODEL, "input": [{"type": "user_input", "content": [
                    {"type": "text", "text": text, "annotations": [{"type": "speech_metadata", "style": STYLE}]}]}],
                "response_format": {"type": "audio"}, "generation_config": {"speech_config": [{"voice": self.voice}]}}
        why = ""
        for wait in (20, 40, 65, 0):
            req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/interactions", json.dumps(body).encode(),
                                         {"Content-Type": "application/json", "x-goog-api-key": self.key})
            try:
                with urllib.request.urlopen(req, timeout=300) as r:
                    d = json.load(r)
                clips = [c["data"] for s in d.get("steps", []) for c in s.get("content") or [] if c.get("type") == "audio" and c.get("data")]
                if clips:
                    audio, rate = sf.read(io.BytesIO(base64.b64decode(clips[-1])), dtype="float32")
                    return (audio if audio.ndim == 1 else audio.mean(axis=1)), rate
                why = "Google's reply had no audio"
            except urllib.error.HTTPError as e:
                text_ = e.read().decode(errors="replace")
                try:
                    why = json.loads(text_)["error"]["message"].splitlines()[0][:220]
                except (ValueError, KeyError, TypeError, AttributeError, IndexError):
                    why = f"HTTP {e.code}"
                if e.code == 429 and re.search(r"(?i)per.?day|daily", text_):
                    raise VoiceUnavailable("Gemini's free voice limit for today is used up")
                if e.code not in (429, 500, 502, 503, 504):
                    raise VoiceUnavailable(f"Google refused the voice request ({why})")
            except (OSError, ValueError, RuntimeError) as e:
                why = f"{type(e).__name__}"
            time.sleep(wait)
        raise VoiceUnavailable(f"Gemini's voice didn't answer ({why})")

    def passage(self, lines):
        say = [spoken(l) for l in lines]
        name = hashlib.sha1(json.dumps([MODEL, STYLE, self.voice, say]).encode()).hexdigest()[:16]
        files = [CACHE / f"{name}-{i}.wav" for i in range(len(say))]
        if not all(f.exists() for f in files):
            audio, rate = self.ask(" <short pause> ".join(say))
            parts = split(audio, rate, say)
            if parts is None:   # can't tell the lines apart, so ask for two halves
                if len(lines) == 1:
                    parts = [audio]
                else:
                    h = len(lines) // 2
                    return self.passage(lines[:h]) + self.passage(lines[h:])
            for f, p in zip(files, parts):
                save(f, p, rate)
        return [take(l, f) for l, f in zip(lines, files)]

    def record(self, scenes, tick=lambda done: None):
        out, i = [[] for _ in scenes], 0
        for _, group in groupby(enumerate(scenes), lambda x: x[1].get("section")):
            rows = [(n, l) for n, s in group for l in lines_of(s)]
            while rows:   # at most about a minute and a half per request
                size, k = 0, 0
                while k < len(rows) and (k == 0 or size + len(rows[k][1]) <= 1400):
                    size, k = size + len(rows[k][1]), k + 1
                for (n, _), t in zip(rows[:k], self.passage([l for _, l in rows[:k]])):
                    out[n].append(t)
                i, rows = rows[k - 1][0], rows[k:]
            tick((i + 1) / len(scenes))
        return out


def narrator(voice, speed=1.0, threads=4):
    if voice.startswith("gemini:"):
        return Gemini(voice, os.environ.get("GEMINI_API_KEY", ""))
    return Kokoro(voice, speed, threads)
