"""Does ODIN pick the right tool? Run: python3 bench/run.py "what I changed"

Nothing really plays or opens. It only checks what ODIN would have done.
"""
import ast
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "odin/agent"), str(ROOT / "odin/tools")]
import app_tools, music_tools, time_tools
from llm import chat
from quick import quick_command

# read main.py instead of importing it, because importing it would start a chat
PROMPT = next(ast.literal_eval(line.value) for line in ast.parse((ROOT / "odin/agent/main.py").read_text()).body
              if isinstance(line, ast.Assign) and line.targets[0].id == "SYSTEM_PROMPT")
TOOLS = [tool for file in (time_tools, app_tools, music_tools) for name, tool in vars(file).items() if name.endswith("_TOOL")]


def clean(value):
    value = unicodedata.normalize("NFD", str(value))  # so Beyoncé and beyonce count as the same
    return " ".join("".join(c for c in value.lower() if c.isalnum() or c == " ").split())


def wanted(text):
    """"music action=skip" -> [("music", {"action": "skip"})]"""
    if text == "none":
        return []
    tools = []
    for part in text.split(" + "):
        name, *words = part.split()
        args = {}
        for word in words:
            if "=" in word:
                key, value = word.split("=")
                args[key] = value
            else:
                args[key] += " " + word
        tools.append((name, args))
    return tools


def same(want, got):
    (name, args), (got_name, got_args) = want, got
    got_args = {k: clean(v) for k, v in got_args.items() if v not in ("", None, False)}
    if got_name == "play_anything":  # it works out by itself if the name is an artist or a song
        return name == "play_artist" and "liked_only" not in args and got_args.get("name") == args["artist"]
    return name == got_name and got_args == args


def passed(want, got):
    left = list(got)
    for tool in want:
        match = next((g for g in left if same(tool, g)), None)
        if not match:
            return False
        left.remove(match)
    return not left


def score(file, show_misses):
    cases = [line.rsplit(" | ", 1) for line in (ROOT / "bench" / file).read_text().splitlines() if line and line[0] != "#"]
    right = 0
    for said, answer in cases:
        # the same order as the real app: quick commands first, then the model
        reply = quick_command(said) or chat([{"role": "system", "content": PROMPT}, {"role": "user", "content": said}],
                                              tools=TOOLS + [music_tools.RENAME_SCHEMA] if music_tools.about_renaming(said) else TOOLS)
        got = [(c["function"]["name"], c["function"].get("arguments") or {}) for c in reply.get("tool_calls", [])]
        if passed(wanted(answer), got):
            right += 1
        elif show_misses:
            print(f"MISS  {said}\n      wanted {answer}\n      got    {got or reply['content'][:90]}", flush=True)
    return right, len(cases)


if __name__ == "__main__":
    start = time.time()
    seen, seen_total = score("cases.txt", True)
    hidden, hidden_total = score("heldout.txt", False)
    print(f"---\ncases:   {seen}/{seen_total}\nheldout: {hidden}/{hidden_total}\nseconds: {time.time() - start:.0f}")
    log = ROOT / "bench/results.tsv"
    if not log.exists():
        log.write_text("cases\theldout\tdescription\n")
    with log.open("a") as file:
        file.write(f"{seen}/{seen_total}\t{hidden}/{hidden_total}\t{' '.join(sys.argv[1:]) or 'no description'}\n")
