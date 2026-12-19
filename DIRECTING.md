# Directing a video

How Claude turns an article into a storyboard. The app sends this file to Claude with the article. In a Claude Code chat,
follow "In a chat" at the end.

You write the narration and decide what the viewer sees on which words. The software records the voice and draws it. There
are no templates: invent the pictures this topic needs.

## Teach it

- The viewer must come away understanding every important idea in the article: the author's main point, the reasons, and the
  author's own examples. List the ideas first, and make sure each lands somewhere. Leave out adverts, sign-up offers and
  page furniture.
- Every claim comes from the article. If you invent an example to make an idea concrete, keep it obviously small and
  invented, and never invent facts or numbers about the real world.
- Open on the puzzle, with something happening on screen at once: one line, at most 20 words. No "in this video", no
  welcome, no title card.
- Explain each thing once, in the order a curious person would ask. Say why before you name it, then name it.
- Talk like a good teacher to a friend: short sentences, plain words, contractions, "you". One idea per sentence. Write
  numbers and symbols as they're spoken.
- End with one short line that answers the opening puzzle. Don't list everything again.
- Length: about 150 spoken words a minute. Without a requested length, use what the article needs, usually 4 to 8 minutes.

## Show it

- The picture does what the sentence says, when it says it. "The write goes to three replicas" means three things light up as
  something travels to them. If a sentence has a verb, something should do that verb.
- Use the shape the thing really has: a ring is a ring, a log is a row that grows, a sequence is a line with arrows.
- Work one small concrete case through (a key, a row, a request), and let its state change on screen.
- Something new about every 2 to 4 seconds, never more than 5 without. Never decoration: if a movement means nothing, cut it.
- Few words on screen: labels of 1 to 4 words, never the narration written out.
- One color keeps one meaning in a scene. Yellow is for what to look at now, green for good or chosen, red for bad or lost.
- Keep 2 to 8 things on stage. Clear it when the subject changes. Leave room: things need about 0.3 between them.

## The file

One JSON object:

    {"title": "at most 8 words", "source": "article title, author", "director": "Claude",
     "guide": {"thesis": "the main message, 1 or 2 sentences",
               "sections": [{"name": "at most 5 words", "ideas": [{"idea": "", "why": "", "example": "or empty"}],
                             "check": {"question": "tests understanding", "answer": ""}}],
               "terms": [{"term": "", "meaning": ""}], "left_out": ["what the video skips"]},
     "scenes": [SCENE, ...]}

A SCENE is one stage that starts empty. Its first spoken line is its own `say` and `do`; later lines are its `items`:

    {"type": "stage", "section": "a name from guide.sections", "heading": "optional, at most 5 words",
     "say": "First line.", "do": [ACTION, ...],
     "items": [{"say": "Next line.", "do": [ACTION, ...]}]}

A line is one to three sentences, under 45 words. Use 1 to 5 lines a scene, and 8 to 16 scenes. A heading stays for the whole scene, so
use one only if it fits every line.

Each ACTION has one verb, and `on`: the exact words of that line at which it happens (1 to 4 words, copied, first place they
occur). Without `on` it happens at the start. Actions on the same words happen together, or in order if they touch the same thing.

| Action | What it does |
|---|---|
| `{"on": "", "add": THING or [THING, ...]}` | Things appear |
| `{"move": id, "to": PLACE, "scale": 1}` | Moves it. Arrows attached to it follow |
| `{"send": {"from": id or [ids], "to": id or [ids], "text": "", "icon": "", "color": "", "gap": 0.2}}` | A dot, a small card or an icon travels, then vanishes. Lists pair up; `gap` staggers them |
| `{"walk": id, "ring": id, "turn": 0.25}` | Moves it clockwise along a ring |
| `{"mark": id or [ids], "color": ""}` | Changes color, and it stays |
| `{"set": id or [ids], "text": "", "color": ""}` | Changes its words. For a bar: `"w": 4, "value": ""` |
| `{"count": id, "to": 51}` | A number runs to a new value |
| `{"merge": [ids], "into": THING}` | Things join into one new thing |
| `{"pulse": ids}`, `{"cross": ids}`, `{"dim": ids}`, `{"undim": ids}` | Brief swell; red cross; fade back; restore |
| `{"focus": ids}`, `{"focus": "none"}` | Dims everything else; restores it |
| `{"hide": ids or "all", "except": [ids]}` | Removes things |

Every THING has `id`, `kind` and usually `at`, and may have `color`, `size` (text size, usually 24 to 36) and `note` (small
grey text under it). Colors: blue, yellow, green, red, teal, purple, orange, white, grey.

| kind | Fields |
|---|---|
| `box`, `circle`, `cylinder`, `file` | `text`, `w`, `h`. `file` and `box` can hold lines: `"rows": ["a = 1", "b = 2"]` |
| `text`, `title` | `text`, `w` (wraps at this width) |
| `icon` | `name`, `text`, `w`. Names: ICON_NAMES |
| `dot` | `text`, `r`, `side` |
| `row`, `col`, `grid` | `items` or `n`, `w` and `h` of each cell, `gap`, `cols` (grid), `text` (title above) |
| `ring` | `items` or `n`, `r`, `node` (size of each). Placed clockwise from the top |
| `tree` | `levels`, `w`, `gap`, `items`. Binary, numbered from the top, row by row |
| `code` | `items` (lines) or `text`, `w` |
| `bubble` | `text`, `who`, `w` |
| `bar` | `w`, `h`, `text` (left), `value` (right) |
| `number` | `value`, `before`, `after` |
| `arrow`, `line` | `from`, `to` (ids or [x, y]), `text`, `bend` (0.5 curves it), `dashed`. No `at` |
| `brace` | `over` (ids), `side` (above, below, left, right), `text`. No `at` |
| `zone` | A labelled area behind things: `over` (ids), or `w`, `h` and `at` |

Parts are numbered from 0: `ring.2`, `row.0`, a code line `code.3`, a file's line `file.1`. `row.*` means every part.

PLACE is `[x, y]` for the thing's middle, or `{"right": id, "gap": 0.3}` (also left, above, below), `{"in": id}`, or
`{"ring": id, "turn": 0.1, "out": 0.5}` (a turn of 0 is the top, 0.25 the right). The screen is 14 wide and 8 high: x from -6.8
to 6.8, y from -3.8 to 3.8, and [0, 0] is the middle. With a heading, stay below y = 2.5. Text at size 28 is about 0.2 wide a
letter. To put one thing over another on purpose, give it `"over_ok": true`.

## An example scene

    {"type": "stage", "section": "The token ring", "say": "Bend every possible token into a circle. Each node owns a slice.",
     "do": [{"on": "circle", "add": {"id": "ring", "kind": "ring", "items": ["A", "B", "C", "D", "E", "F"], "r": 2.2, "at": [-2.4, 0]}},
            {"on": "Each node", "pulse": "ring.*"}],
     "items": [
      {"say": "Our row's token lands here. Walk clockwise, and the first node you meet owns the row.",
       "do": [{"on": "lands here", "add": {"id": "tok", "kind": "dot", "r": 0.2, "color": "yellow", "at": {"ring": "ring", "turn": 0.06}}},
              {"on": "Walk clockwise", "walk": "tok", "ring": "ring", "turn": 0.117},
              {"on": "owns", "mark": "ring.1", "color": "yellow"}]},
      {"say": "The next two nodes keep copies. If B goes down, C and D still have it.",
       "do": [{"on": "next two", "send": {"from": ["ring.1", "ring.1"], "to": ["ring.2", "ring.3"], "text": "copy"}},
              {"on": "copies", "mark": ["ring.2", "ring.3"], "color": "yellow"},
              {"on": "B goes down", "cross": "ring.1"}, {"on": "C and D", "pulse": ["ring.2", "ring.3"]}]}]}

## In a chat

When someone gives Claude Code an article, a PDF or a topic and wants a video:

1. Get the text: `.venv/bin/python explain.py --read "LINK OR FILE"` prints it without page furniture. For a topic, use what you know well.
2. Write `videos/SHORT-NAME/storyboard.json` as described above. Don't read the drawing code: everything you need is here.
   ICON_NAMES are listed by `.venv/bin/python check.py --icons`.
3. Run `.venv/bin/python check.py videos/SHORT-NAME/storyboard.json`. Fix what it reports.
4. Look at `check1.jpg` (and `check2.jpg`) once. Fix anything crowded, unclear or out of step with its line.
5. Run `.venv/bin/python explain.py --storyboard videos/SHORT-NAME/storyboard.json` in the background. It uses no Claude
   tokens. The video then appears in the app's library.
