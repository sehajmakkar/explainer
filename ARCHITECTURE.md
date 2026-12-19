# Architecture

Explainer is a local web app in a Mac window. A small server keeps a queue, and each video is made by its own process.

```mermaid
flowchart LR
  subgraph Mac["Your Mac"]
    App["Explainer.app<br/>mac/main.swift"] -->|starts and stops| Server["app.py<br/>server and queue"]
    App -->|shows| Page["app.html"]
    Page <-->|localhost:8765| Server
    Server -->|one process per video| Job["explain.py"]
    Job --> Writer["writer.py<br/>script"]
    Job --> Voice["voice.py<br/>Kokoro"]
    Job --> Scenes["scenes.py + look.py<br/>Manim drawings"]
    Job --> FF["ffmpeg"]
    FF --> Files[("videos/")]
    Files --> Server
    Writer --> Qwen["Ollama<br/>Qwen3.5 9B"]
    Job --> Director["director.py + DIRECTING.md"]
    Director --> CC["Claude Code<br/>signed in to your plan"]
  end
  CC -.->|only if you choose it| Claude["Claude"]
  Writer -.->|only if you choose it| Gemini["Gemini API"]
  Voice -.->|only if you choose it| Gemini
```

| File | What it does |
|---|---|
| `mac/main.swift` | The window. Starts the server when opened, and stops it when quit |
| `app.py` | Serves the page and the videos, and runs the queue. Python standard library only |
| `app.html` | The whole interface in one file |
| `explain.py` | Makes one video: reads, calls the AI, records, draws, joins. Also the command line tool |
| `writer.py` | Turns the article into a storyboard, with Qwen or Gemini |
| `director.py` | Turns the article into a storyboard, with Claude through Claude Code |
| `DIRECTING.md` | The instructions Claude follows, in the app and in a chat |
| `check.py` | Finds mistakes in a storyboard and pictures every line, without making the video |
| `voice.py` | Narration, with Kokoro on the Mac or Gemini's voices |
| `scenes.py` | Draws one scene, timed to its recording |
| `stage.py` | The free-form scene Claude uses |
| `look.py` | Fonts, colors, text and 31 hand-drawn pictures |

## Making one video

```mermaid
sequenceDiagram
  participant E as explain.py
  participant W as writer.py
  participant Q as Qwen
  participant K as voice.py
  participant M as Manim
  E->>E: Fetch the page, keep its headings
  E->>W: Article
  W->>W: Split it along the author's headings
  W->>Q: Beginning and end of the article
  Q-->>W: Main message, opening, closing
  loop Each passage
    W->>Q: That passage only
    Q-->>W: Ideas, scenes, a question
    W->>W: Look for faulty lines
    opt Some lines are faulty
      W->>Q: Rewrite just those lines
    end
    W-)K: Record this part (in the background)
  end
  E->>K: Record anything missing
  par Up to 3 scenes at once
    E->>M: Scene and its recordings
    M-->>E: Clip
  end
  E->>E: ffmpeg joins clips, voice and captions
```

### The AI never writes code

The model fills in a form (a JSON schema) for one of 18 scene types, and hand-written code draws it. Small models often
get animation code wrong, but they can fill in a form. A scene looks like this:

```json
{
  "type": "fan", "heading": "Why routing helps",
  "say": "Without this step, one kind of request can break another.",
  "start": "Customer message", "splitter": "Router", "paths": "one", "result": "",
  "items": [
    {"label": "General questions", "say": "Simple queries go to smaller, faster models."},
    {"label": "Hard problems", "say": "Unusual cases go to more capable models."}
  ]
}
```

Every item has its own `say` line and its own piece of audio. A drawing appears when its line starts, so picture and voice
can't drift apart.

### Passage by passage

An earlier version took notes on the whole article and then planned from the notes. The 9B model dropped whole sections
that way. Now `passages()` splits the article along its headings, merges very short parts and divides very long ones, and
each request contains that part's own text. So no section can be skipped. Articles without headings are split by length.

Gemini can hold the whole article, so it works differently: one request for notes, one for a plan, one or two for all the
scenes, and one to check them against the source. The free tier limits requests, so fewer is better. A concept without an
article also follows this path, on either engine.

### Checking the script

`faults()` finds lines that repeat earlier ones, don't fit the screen, mention "the article", or contain a number that
isn't in the source. `repair()` sends only those lines back. Rewriting whole sections was slower and spoiled good lines.
`clean()` then replaces scenes that would mislead, such as a chart with invented numbers.

If a scene fails to draw, its words are shown as plain text and the error goes to `errors.log`, so the video still finishes.

### The voice

Kokoro records one line at a time, so each line's length is known exactly. Gemini records up to about 1,400 characters of
a section in one request, because a voice that sees the next sentence sounds like it's going somewhere. But the drawings
need to know when each line starts, and the reply doesn't say.

So `split()` finds the pauses in the recording and pairs them, in order, with the punctuation in the text. It picks the
pairing where each stretch of speech lasts about as long as its words should. If no pairing fits, it asks again for
smaller pieces. Tested on Kokoro speech joined with random pauses: with the long pauses we ask Gemini for, all 1,940 lines
were cut correctly, and with short, natural ones, 97% were. In the first real Gemini recording, a 3-minute video, a speech
recognizer found all 33 lines in the right place.

A video never mixes narrators. If Gemini can't finish, Kokoro records everything, and what Gemini did record is kept for
the next try.

## The queue

Up to 3 videos are in progress at once. Before a heavy stage, a video's process asks the server for a turn and waits.

```mermaid
stateDiagram-v2
  [*] --> waiting: added
  waiting --> reading: fewer than 3 in progress
  reading --> writing: gets the writing turn
  writing --> drawing: gets the drawing turn
  drawing --> done
  reading --> failed: page can't be read
  writing --> failed
  drawing --> failed
  failed --> waiting: Try again
  done --> [*]
```

| Turn (`SLOTS` in `app.py`) | At once | Why |
|---|---|---|
| `local` | 1 | The model takes 8 to 9 GB, so there's only room for one |
| `gemini` | 3 | The work happens on Google's servers |
| `draw` | 1 | Drawing already uses several cores |

So one article is written while the one before it is drawn:

```mermaid
gantt
  title Three articles (not to scale)
  dateFormat HH:mm
  axisFormat %M min
  section First
  Write and record :00:00, 00:10
  Draw :active, 00:10, 00:13
  section Second
  Wait :done, 00:00, 00:10
  Write and record :00:10, 00:20
  Draw :active, 00:20, 00:23
  section Third
  Wait :done, 00:00, 00:20
  Write and record :00:20, 00:30
  Draw :active, 00:30, 00:33
```

Messages are one JSON object per line on the process's output, prefixed with `@@`: `{"want": "draw"}`, `{"stage": …}`,
`{"board": …}`, `{"finished": …}`. The server answers a `want` by writing `go` to its input.

- **Quitting:** the queue is saved in `.cache/queue.json`. A video whose script was finished goes straight to drawing.
- **Stopping:** each video runs in its own process group, so stopping it also stops the model and the drawing.
- **Staying out of the way:** videos run at low priority, and `caffeinate` keeps the Mac awake until they're done.

## Safety

- The server only listens on `127.0.0.1` and checks the `Host` header, so other devices can't reach it.
- Changes need an `X-Explainer` header, which other websites can't send, so a page you visit can't start or stop videos.
- A Gemini key is stored in `.env`, readable only by you and ignored by Git.
- Article text goes to the model as material to explain, with instructions to ignore commands inside it. The model has no
  tools, so the worst a hostile article can do is produce a bad script.

## Files for each video

```
videos/some-article/
  storyboard.json   the script, which you can edit
  video.mp4         with switchable captions
  captions.srt
  notes.md          the study guide
  timeline.json     when each line and chapter starts
  thumb.jpg
```

## Claude's path

Qwen and Gemini fill in forms for 18 kinds of scene. Claude instead gets a stage: 21 kinds of simple things (boxes, rings, trees, rows,
files, arrows) and 14 actions (add, move, send, mark, merge, count and so on). It's still data, not code, so a script can't
run anything.

1. `director.py` sends `DIRECTING.md` and the article in one request. Claude Code runs with no tools, no settings, an empty folder
   and no API keys in its environment.
2. `check.py` draws the end of every line without animation, in about 5 seconds. It reports words that aren't in the line, things that
   don't exist, overlaps, anything off the screen, and more than 5 seconds without a change.
3. If there are mistakes, a second request sends only the faulty scenes back.
4. Each action names the words it happens on. `stage.py` finds those words in the recording by matching its pauses to the line's
   punctuation, and estimates by length between pauses.

## Not tested yet

- Claude from the app with a real sign-in (only with a stand-in that returns a real storyboard)

- Writing scripts with Gemini and a real key (only with a stand-in that returns random valid answers)
- Other Macs, and Macs with less than 16 GB
