# Explainer

Turns articles, PDFs and concepts into narrated, animated videos. Start with ARCHITECTURE.md (how it works) and
DESIGN.md (how videos should look and teach).

## Commits

- Commit finished work, with a message that says what changed and why.
- Every commit is authored by the repository owner alone. Never add a `Co-Authored-By` line, a "Generated with" line, or
  any other mention of an AI assistant to commits or pull requests.
- Use the name and email already set in this repository's Git config.
- Never commit `.env`, `videos/`, `models/` or `.cache/`.

## Working on it

- Run Python with `.venv/bin/python`. If it's missing, run `./setup.sh`.
- `PORT=8770 .venv/bin/python app.py --no-open` runs a second copy without disturbing the app on port 8765.
- Never read or print the key in `.env`. The user adds it in the app.

## Making a video in a chat

When the user gives an article, a PDF, a link or a topic and wants a video, follow DIRECTING.md, including "In a chat". Don't read the
drawing code for this. Keep it cheap: write the storyboard once, check it, look at the pictures once, then let the software
record and draw.
