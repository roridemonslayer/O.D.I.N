# ODIN autoresearch

Same idea as [karpathy/autoresearch](https://github.com/karpathy/autoresearch): change one thing, run a locked test, keep it only if the score goes up.

**You can change:** `SYSTEM_PROMPT` in `odin/agent/main.py`, `odin/agent/quick.py`, and the tool descriptions in `odin/tools/`.

**You can't change during a run:** anything in `bench/`. Don't open `heldout.txt`.

## The loop

1. Read `results.tsv` and the latest misses. Pick one idea.
2. Make the change.
3. Run `python3 bench/run.py "what I changed"`. It takes a few minutes and adds a row to `results.tsv`.
4. Keep it if `cases` went up and `heldout` didn't go down. Commit only the files you changed.
5. Otherwise undo only your own change. Never use `git reset --hard`, because Rori may have unsaved work.

Fix the kind of mistake, not the exact sentence. If `cases` goes up and `heldout` doesn't, you're probably just memorizing the test. If the scores tie, keep the simpler version.

Stop after 5 experiments, or 2 in a row that don't help. Rori uses ODIN on the same laptop, and running this slows it down.

## Adding tests

When ODIN gets something wrong in real life, add it to the "real" part of `cases.txt` between runs, never during one. Scores from before and after adding cases can't be compared directly.
