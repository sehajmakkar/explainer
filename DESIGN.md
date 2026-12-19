# Design

The goal: after watching, you understand the author's ideas about as well as if you had read the article closely.
Everything else, including the animation, serves that.

## What 3Blue1Brown does

We measured a 7:57 clip of "LLMs explained briefly" and took these lessons from it:

| In the clip | Here |
|---|---|
| Shows real content, not labels that stand for it | Scenes show the actual message, prompt or code |
| A concrete case first, then the idea behind it | Each part is an example scene, then a drawing of the general idea |
| Something meaningful is nearly always moving | Dots travel along arrows, and text appears at speaking speed |
| Few headings, pure black, a serif math font | The same, using Computer Modern |
| Color means something | Blue for context, yellow for what matters now |

In the clip the picture is still for about 24% of the time. Our first version was at 89%, and a later full video at 71%.
Changes since then add visible motion, but no full video has been measured with them. The measurement counts a small moving
dot on black as still, so it's a rough guide and not a target to chase.

## How a part teaches

```mermaid
flowchart LR
  A["Something specific<br/>happens"] --> B["The idea<br/>gets its name"] --> C["Why it works,<br/>and when to use it"] --> D["A question<br/>to check yourself"]
```

- Use the author's own examples. If more detail is needed, make up a small case and never present it as the author's.
- Every line says why, not only what.
- Talk to one curious person, in short sentences.
- Never say "the article" or "in this video". Teach the idea itself.

## Scene types

![All the scene types](docs/images/scenes.png)

| To show | Use |
|---|---|
| How a system treats different cases | `machine`, `chat` |
| A real passage, with phrases explained | `example`, `code` |
| Steps, or steps that repeat | `flow`, `cycle` |
| One thing going several ways | `fan` |
| Parts of a whole, or layers | `map`, `stack` |
| Two things side by side | `compare` |
| Numbers and trends | `bars`, `proportion`, `graph`, `formula` |
| A short list, when nothing else fits | `points` |
| Opening and closing | `title`, `statement` |

The local model is only offered types that suit the passage. For example, it can't choose `bars` unless the passage has
real percentages. It also can't use the same type twice in a row for examples or for drawings.

## Look

| Role | Color |
|---|---|
| Background | `#000000` |
| Main text | `#FFFFFF` |
| Context, first item | `#58C4DD` blue |
| What matters now | `#FFF05A` yellow |
| Right | `#83C167` green |
| Wrong | `#FC6255` red |
| Waiting or inactive | `#8C8C8C` grey |

- **Type:** Computer Modern for videos and headings, the Mac's system font for controls, and Menlo for code.
- **Timing:** a drawing appears when the voice names it. Earlier items dim, then all come back for the last look.
- **Empty places:** while the opening line plays, faint outlines show where things will go, so the screen is never bare.
- **Pictures:** code picks from 31 line drawings. A row gets pictures only if every item has a different fitting one.
  Otherwise they're all boxes, because a wrong picture is worse than none.

## Interface

![The watch screen](docs/images/watch.png)

- **One box for everything.** A link, pasted text or a question all go in the same place, and the app works out which it is.
- **No surprises while you watch.** A finished video waits in the list with a Watch button. It never takes over the screen.
- **Problems say what to do.** A page that can't be read fails within seconds, and tells you to paste its text instead.
- **Learning doesn't end with the video.** The study guide lists each idea with its reason and example, links to the
  moment it's explained, and ends with questions.
- **You have the last word.** Any line of narration can be edited, and the video is redrawn to match.

## What the templates got wrong

The first Cassandra video was accurate line by line and still taught badly. The title card stayed up for 28 seconds, each spoken line got one
change on screen even when it lasted 14 seconds, and steps that happen in order were drawn as alternatives, because no template fit. So with Claude:

- There are no templates. The picture takes the shape the thing has: a ring is drawn as a ring.
- Every change is tied to the words that mention it, every few seconds.
- The opening is one line, at most 20 words, with something already happening. No title card.
- Motion that means nothing is left out, even if the picture rests for a moment.

## What we decided against

| Idea | Why not |
|---|---|
| Letting the AI write Manim code | It often breaks, a broken scene means no video, and it would run unchecked code on your Mac. Claude composes scenes from simple parts instead |
| Hosting it on Vercel | It can't run the model or the drawing, so your Mac would still have to be on |
| Writing several scripts at once on the Mac | There's only memory for one model, and the first video would finish later |
| Having the 9B model check its own facts | In our test it broke more lines than it fixed. Gemini does get this step |
