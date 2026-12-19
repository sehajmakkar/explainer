"""Claude as the director: it writes the whole storyboard, through the Claude Code command and the person's own plan.

No API key is used, ever. If one is set on this Mac, it's hidden from Claude Code, because a key would be billed.
Claude gets DIRECTING.md and the article, and no tools: it can't read files or run anything.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODELS = {"opus": "claude-opus-5-5", "sonnet": "claude-sonnet-5-5"}
SIGN_IN = "Claude Code isn't signed in to your Claude plan. Open Terminal, run: claude auth login --claudeai, and try again."


def command():
    spot = Path.home() / ".local/bin/claude"   # not on the path of apps opened from the Dock
    return shutil.which("claude") or (str(spot) if spot.exists() else None)


def plan_only():
    """The environment without anything that would bill an API account or tie this to another session."""
    return {k: v for k, v in os.environ.items() if not re.match(r"ANTHROPIC_|CLAUDECODE|CLAUDE_CODE_(?!OAUTH_TOKEN$)|GEMINI_", k)}


def signed_in():
    if not command():
        return False
    try:
        r = subprocess.run([command(), "auth", "status"], capture_output=True, text=True, timeout=20, env=plan_only())
        d = json.loads(r.stdout)
        return bool(d.get("loggedIn")) and d.get("authMethod") in ("claude.ai", "oauth_token")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False


class Claude:
    name = "Claude"

    def __init__(self, model=None, effort="medium"):
        if not command():
            raise RuntimeError("Claude Code isn't installed. Get it at https://claude.com/claude-code")
        if not signed_in():
            raise RuntimeError(SIGN_IN)
        self.model, self.effort, self.used = MODELS.get(model, model or MODELS["opus"]), effort, []

    def ask(self, prompt, system):
        with tempfile.TemporaryDirectory() as empty:   # nothing of the person's is in reach
            r = subprocess.run([command(), "-p", "--model", self.model, "--effort", self.effort, "--system-prompt", system, "--tools", "",
                                "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands", "--no-session-persistence",
                                "--output-format", "json"],
                               input=prompt, capture_output=True, text=True, cwd=empty, env=plan_only(), timeout=1800)
        try:
            d = json.loads(r.stdout)
        except ValueError:
            raise RuntimeError(f"Claude Code didn't answer: {(r.stderr or r.stdout).strip()[-300:]}")
        if d.get("is_error"):
            raise RuntimeError(f"Claude: {str(d.get('result'))[:300]}")
        self.used.append(d.get("usage") or {})
        return d["result"]

    def tokens(self):
        read = sum(u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0) for u in self.used)
        return read, sum(u.get("output_tokens", 0) for u in self.used)

    def close(self):
        pass


def parse(reply):
    a, b = reply.find("{"), reply.rfind("}")
    if a < 0 or b < a:
        raise ValueError("there was no JSON in the reply")
    return json.loads(reply[a:b + 1])


def guide():
    from look import ICONS
    text = (HERE / "DIRECTING.md").read_text().split("## In a chat")[0]
    return text.replace("ICON_NAMES", ", ".join(ICONS)) + "\nReply with the JSON object alone: no comments, no code fence, no line breaks inside it."


def broken(board):
    """What makes a reply unusable, or None."""
    try:
        for s in board["scenes"]:
            assert s["type"] == "stage" and s["say"].strip() and s["section"], "a scene lacks type, say or section"
            assert all(i["say"].strip() for i in s.get("items", [])), "an item lacks say"
        assert len(board["scenes"]) > 2 and board["title"], "too few scenes"
        g = board["guide"]
        assert g["thesis"] and g["sections"] and isinstance(g["terms"], list) and isinstance(g["left_out"], list), "guide is incomplete"
        for s in g["sections"]:
            s["check"]["question"], s["check"]["answer"], s["name"]
            assert all(x["idea"] and "why" in x and "example" in x for x in s["ideas"]), "an idea lacks why or example"
    except (KeyError, TypeError, AssertionError, AttributeError) as e:
        return f"{type(e).__name__}: {e}"


def direct(ai, title, text, minutes, topic, quick, log, progress):
    """Write the storyboard, check it, and have Claude mend only the scenes with mistakes."""
    from check import check
    progress("Claude is planning and writing", 0.08)
    ask = [f"Make a video that explains this concept: {topic}" if topic else f"Make a video that teaches this article.\n\nTITLE: {title}\n<article>\n{text}\n</article>",
           f"Length: about {minutes:g} minutes, {int(minutes * 150)} spoken words." if minutes else
           "Length: 2 to 3 minutes, only the most important ideas." if quick else "Length: what the content needs."]
    system, prompt = guide(), "\n\n".join(ask)
    for attempt in range(2):
        try:
            board = parse(ai.ask(prompt, system))
            wrong = broken(board)
        except ValueError as e:
            board, wrong = None, str(e)
        if not wrong:
            break
        log(f"   unusable reply ({wrong}), asking again")
        prompt = "\n\n".join(ask) + f"\n\nAn earlier reply couldn't be used: {wrong}. Follow the format exactly."
    else:
        raise RuntimeError("Claude's replies couldn't be used. Try again.")

    progress("Checking the drawings", 0.5)
    notes, words = check(board)
    log(f"   {len(board['scenes'])} scenes, {words:,} words, {len(notes)} things to fix")
    bad = sorted({int(m[1]) for n in notes if (m := re.match(r"scene (\d+):", n))})
    if bad:
        progress("Claude is fixing the drawings", 0.53)
        reply = ai.ask("These scenes of a storyboard have mistakes. Fix them, changing nothing else, and reply with "
                       '{"scenes": {"NUMBER": SCENE, ...}} holding only these scenes, complete.\n\nMISTAKES\n' + "\n".join(notes) +
                       "\n\nSCENES\n" + json.dumps({str(n): board["scenes"][n] for n in bad}, ensure_ascii=False), system)
        try:
            fixed = json.loads(json.dumps(board))
            for n, s in parse(reply)["scenes"].items():
                if int(n) in bad:
                    fixed["scenes"][int(n)] = s
            if not broken(fixed) and len(after := check(fixed)[0]) <= len(notes):
                board, notes = fixed, after
        except (ValueError, KeyError, AttributeError, TypeError):
            pass
        log(f"   {len(notes)} left after fixing")
    board.update(source=topic or board.get("source") or title, director=ai.model, notes=notes)
    read, wrote = ai.tokens()
    log(f"   Claude read {read:,} tokens and wrote {wrote:,}")
    board["tokens"] = {"read": read, "wrote": wrote}
    return board
