"""Did a change break a command that used to work? Run: python3 bench/check.py

Takes under a second, because it only tests the clear commands in quick.py, not the model.
locked.txt lists every message quick.py handles. If one stops working, this says so.
After adding new commands, run it with --lock to add them to the list.
"""
import sys
from run import ROOT, passed, quick_command, wanted

LOCKED = ROOT / "bench/locked.txt"
cases = dict(line.rsplit(" | ", 1) for line in (ROOT / "bench/cases.txt").read_text().splitlines() if line and line[0] != "#")
locked = set(LOCKED.read_text().splitlines()) if LOCKED.exists() else set()

works, broken = [], []
for said, answer in cases.items():
    reply = quick_command(said)
    got = [(c["function"]["name"], c["function"]["arguments"]) for c in reply["tool_calls"]] if reply else None
    if got and passed(wanted(answer), got):
        works.append(said)
    elif got or said in locked:
        broken.append(f"BROKEN  {said}\n        wanted {answer}\n        got    {got or 'nothing, so it goes to the model'}")
broken += [f"MISSING {said} is locked but not in cases.txt" for said in locked - set(cases)]

print("\n".join(broken + [f"{len(works)} direct commands work, {len(broken)} broken"]))
if "--lock" in sys.argv and not broken:
    LOCKED.write_text("\n".join(sorted(works)) + "\n")
    print(f"locked {len(works)}")
sys.exit(bool(broken))
