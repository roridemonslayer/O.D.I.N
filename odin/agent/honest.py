import re

from llm import chat

# The model sometimes says "Playing Ivy" or "couldn't find it on Spotify" without using a tool,
# so nothing really happened. This file catches that before Rori sees it.

DID = "opened|paused|skipped|queued|resumed|unpaused|played|started playing"
DOING = "playing|opening|pausing|skipping|queuing|resuming|putting on|turning on|turning off"
SAYING = r"(?! (?:it (?:cool|safe|by ear)|hard to get|along|to|up)\b)"  # "playing it cool" and "open to that" aren't claims
CLAIMS = re.compile(
    rf"^(?:okay|ok|alright|sure|got it|done|yep|yeah)?[,.! ]*(?:now |already |just )?(?:{DOING}|{DID})\b{SAYING}"
    rf"|(?:\bis|\w's) (?:now |already |currently )playing\b"
    rf"|\bi(?:'ve| have)? (?:just )?(?:opened|paused|skipped|queued|resumed|put on|started playing|turned (?:on|off))\b"
    rf"|\bi(?:'ll|'m| will| am) (?:now |just )?(?:play|put on|open|queue|skip|pause|playing|putting on|opening|queuing|skipping|pausing)\b{SAYING}"
    rf"|\b(?:added|removed|renamed|updated)\b.*\b(?:liked|likes|playlist)\b"
    rf"|\b(?:couldn't|can't|cannot|could not|didn't) (?:find|open|play)\b.*\bspotify\b"
)
NUDGE = ("(Rori can't see this note. You just answered as if you had done something, but you didn't call a tool, so nothing happened. "
         "If Rori asked for music or an app, or said yes to your suggestion, call the right tool now. Fix typos in names first. "
         "If no tool fits, say plainly that you didn't do it.)")
# texting.py sends the texts, never the model. So if the model talks as if it's sending one, or copies "Send it?", it's made up
TEXTS = re.compile(
    r"\bi(?:'ve| have|'ll| will|'m| am)? (?:just |now )?(?:texted|messaged|texting|messaging|text|message|sent|send|sending)\b"
    r"|^(?:okay|ok|sure|got it|done)?[,.! ]*(?:texting|messaging|(?:text|message) sent|sent)\b"
    r"|^send it\?$|[\"\u201c\u201d] ?send it\?$|^to [^:]{1,40}: ?[\"\u201c]"
    r"|\b(?:can't|cannot|didn't|couldn't) (?:actually )?(?:send|text|message)\b"
    r"|\b(?:can't|cannot|don't|unable to) (?:actually )?(?:handle|do|respond to|reply to|access|read) (?:your |any )?(?:text|messag)"
)
TEXT_HELP = "I didn't send anything. To text someone, start with text and their name, like: text Jordan I'm outside."
ADMIT = "I didn't actually do anything there. Give me the exact song, artist or app and I'll try again."


def claims_action(sentence):
    """True if a sentence says ODIN did something, or tried to. Questions don't count."""
    said = sentence.lower().replace("\u2019", "'").strip()
    return bool(TEXTS.search(said)) or (not said.endswith("?") and bool(CLAIMS.search(said)))


def checked_chat(messages, tools, show):
    """Like chat, but shows one sentence at a time, and stops at the first one that claims an action.
    Returns (reply, whether it made a claim without using a tool)."""
    waiting, claimed = "", False

    def check(words, finished=False):
        nonlocal waiting, claimed
        waiting += words
        while waiting and not claimed:
            end = re.search(r"[.!?]+\s+|\n+", waiting)
            if not end and not finished:
                return
            cut = end.end() if end else len(waiting)
            if claims_action(waiting[:cut]):
                claimed = True
                return
            show(waiting[:cut])
            waiting = waiting[cut:]

    reply = chat(messages, tools=tools, show=check)
    if reply.get("tool_calls"):
        return reply, False  # it's really doing it
    check("", finished=True)
    return reply, claimed


def honest_chat(messages, tools, show):
    """Ask the model. If it claims something it didn't do, make it try once more, then admit it."""
    reply, claimed = checked_chat(messages, tools, show)
    if not claimed:
        return reply
    # asking again can't help with a text, because the model has no way to send one
    if any(TEXTS.search(part.strip()) for part in re.split(r"(?<=[.!?])\s+", reply["content"].lower().replace("\u2019", "'"))):
        show(TEXT_HELP)
        return {"role": "assistant", "content": TEXT_HELP}
    # the false claim and the note aren't saved, so they can't confuse ODIN later
    reply, claimed = checked_chat(messages + [reply, {"role": "user", "content": NUDGE}], tools, show)
    if claimed:
        show(ADMIT)
        return {"role": "assistant", "content": ADMIT}
    return reply
