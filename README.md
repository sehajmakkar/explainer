# Explainer

Turns articles, PDFs and concepts into narrated, animated videos you can learn from. Free, and runs on your Mac.
The drawings take after 3Blue1Brown: black background, few words, and one thing happening at a time.

![The home screen with three videos in progress](docs/images/home.png)

| Steps in order | A loop |
|---|---|
| ![Animation: three steps appear one by one](docs/images/flow.gif) | ![Animation: two parts pass work back and forth](docs/images/loop.gif) |

[How it's built](ARCHITECTURE.md) · [Why it looks and teaches the way it does](DESIGN.md)

## Setting it up

You need an Apple silicon Mac with 16 GB of memory, [Homebrew](https://brew.sh), Xcode's command line tools, and about
9 GB of disk space. It has only been run on an M4 with 16 GB.

```bash
./setup.sh
```

```bash
ollama serve & sleep 3; ollama pull qwen3.5:9b
```

```bash
mac/build.sh
```

You can skip the second command if you'll only use Claude or Gemini.

## Using it

Open **Explainer.app**. Paste a link, the text of an article, or a question, then click **Make video**.
To keep it in the Dock, right-click its icon there and choose Options > Keep in Dock.

- **Several at once:** paste one link per line, or add several PDFs. They line up, and you can add more at any time.
- **Detail:** Thorough gives every part of the article an example and a drawing. Quick gives each part one short scene.
- **While it works:** you can close the window. Keep the Mac plugged in with its lid open. If you quit, unfinished
  videos start again next time.
- **Watching:** each video has chapters, captions, a study guide with questions, a transcript, and a script editor
  that redraws the video with your changes.

The app must stay in this folder, next to the other files. `Explainer.command` opens the same page in your browser instead.

## Choosing the AI

| | Claude, your plan | On this Mac | Gemini free tier |
|---|---|---|---|
| Drawings | Invented for each article, timed to the words | 18 fixed kinds of scene | The same 18 |
| Cost | No extra charge, but it uses your plan's limits | Free | Free, with a daily limit |
| Privacy | Your text goes to Anthropic | Nothing leaves your Mac | Google may use your text to improve its products |
| Model | Opus 5.5 or Sonnet 5.5 through Claude Code | Qwen3.5 9B through Ollama | Gemini Flash, then Flash-Lite if Flash is unavailable |

### Claude

Claude writes the script and decides what moves on which words. Recording and drawing still happen on your Mac. There are two ways in,
and neither uses an API key:

- **From the app:** install [Claude Code](https://claude.com/claude-code), sign in once with the command below, then choose Claude under AI.
- **From a Claude Code chat** opened in this folder: give it a link, a PDF or a topic and ask for a video. It can also look at the
  drawings and change them when you ask.

```bash
claude auth login --claudeai
```

If an Anthropic API key is set on your Mac, the app hides it from Claude Code, so a video is never billed to it. This path has been
tested with a stand-in for the command, and by writing two videos in a chat, but not yet from the app with a real plan.

### Gemini

For Gemini, choose it under AI or Voice and paste a key from https://aistudio.google.com/apikey. Don't turn on billing in that
Google project if you want it to stay free. The voices have been used with a real key, but
script writing has only been tested with a stand-in.

### Voices

- **Gemini** (Achird, Sulafat, Sadaltager, Puck): told to speak like a teacher explaining to a friend. It records a whole
  section at a time, so the sentences flow. The narration is sent to Google, and the free tier has a daily limit. If it
  runs out, the video uses Heart instead and tells you.
- **On this Mac** (Heart, Michael, Emma, George): free without limits and private, but plainer, because each line is
  recorded separately and the voice can't be told how to speak.

Achird is the default once you've added a key, and Heart before that. You can pick the AI and the voice separately. To change a finished video's voice, open **Edit script**, choose another
voice, then **Save and redraw**.

![A video with its chapters and study guide](docs/images/watch.png)

## What it uses

Measured on an M4 with 16 GB:

| | Memory | Processor |
|---|---|---|
| Writing (Qwen) | 8 to 9 GB | The graphics chip, fully. Little else |
| Voice (Kokoro) | 0.6 GB | About 2 of 10 cores |
| Drawing (Manim, 3 scenes at once) | About 1 GB | Up to 3 of 10 cores |

Making a video takes most of the memory of a 16 GB Mac, so other apps can feel slow. Queued videos add little, because
only one is written and one is drawn at a time. To keep the Mac free, use Gemini for the writing, or let videos run while
you're away.

## Limits

The local model is small. Code catches lines that repeat, don't fit the screen or use numbers that aren't in the source,
but not every mistake. For anything important, compare with the original article. It's
weakest on questions with no article: asked about softmax, it made up the worked numbers. Use Gemini for those.

## From the Terminal

```bash
./explain https://example.com/article
./explain notes.pdf --quick
./explain --topic "How does public-key encryption work?" --minutes 5
./explain --storyboard videos/your-video/storyboard.json
```

The last one redraws a video after you edit its script. Run `./explain --help` for the voice, quality and model options.
Each video's folder in `videos/` holds `video.mp4`, `notes.md`, `storyboard.json` and `captions.srt`.

## License

[MIT](LICENSE). Use it, change it and share it.
