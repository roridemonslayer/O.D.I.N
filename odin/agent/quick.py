import re

# Clear commands don't need the model to figure them out. This file spots them
# and answers in the same shape the model would, so main.py treats both the same.
# Anything it isn't sure about returns None and goes to the model.

EXACT = {
    "skip": ("music", {"action": "skip"}),
    "pause": ("music", {"action": "pause"}),
    "resume": ("music", {"action": "play"}),
    "previous": ("music", {"action": "previous"}),
    "time": ("get_time", {}),
}
SAME_AS = {
    "skip": ["skip", "next", "skip this", "skip it", "skip this song", "skip the song", "next song", "play the next song"],
    "pause": ["pause", "stop", "pause it", "pause the music", "pause music", "stop the music", "stop music", "pause this", "pause the song"],
    "resume": ["play", "resume", "unpause", "keep playing", "play music", "play some music", "play the music", "resume the music"],
    "previous": ["previous", "go back", "previous song", "last song", "play the last song"],
    "time": ["what time is it", "what's the time", "whats the time", "time"],
}
PHRASES = {phrase: EXACT[name] for name, phrases in SAME_AS.items() for phrase in phrases}

# words that mean "any song", not a real title
ANY_SONG = r"(?:some |a |any )?(?:songs?|music|something|anything|stuff|tracks?)"
LIKED = r"(?:from|in|off) my (?:likes|liked(?: songs)?|saved(?: songs)?)"


def quick_command(text):
    """A tool call if the message is a clear command, otherwise None."""
    said = text.lower().strip().rstrip("?!. ")
    said = re.sub(r"^(?:hey |hi |yo |ok |okay )?(?:odin)?[, ]*", "", said)
    said = re.sub(r"^(?:can|could|will|would) (?:you|u) (?:please |pls )?", "", said)
    said = re.sub(r"^(?:please|pls) | (?:please|pls|for me)$", "", said).strip()

    if said in PHRASES:
        return call(*PHRASES[said])
    if re.search(r"\b(?:and|then|also|plus)\b|,", said):
        return None  # might be two requests, so let the model read it

    if found := re.fullmatch(rf"play (?:{ANY_SONG} by |some )?(.+?) {LIKED}", said):
        if " by " not in found[1] and not re.fullmatch(ANY_SONG, found[1]):
            return call("play_artist", {"artist": found[1], "liked_only": True})
        return None
    if found := re.fullmatch(rf"play {ANY_SONG} by (.+)", said):
        return call("play_artist", {"artist": found[1]})
    if found := re.fullmatch(r"play (.+) by (.+)", said):
        return call("play_song", {"title": found[1], "artist": found[2]})
    if found := re.fullmatch(r"play some (.+)", said):
        return call("play_artist", {"artist": found[1]})
    return None


def call(name, args):
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": name, "arguments": args}}]}


if __name__ == "__main__":
    for line in ["skip", "Hey ODIN, can you skip?", "pause the music", "play songs by future", "play some deftones",
                 "can you play some deftones from my liked songs?", "play digital bath by deftones", "play some music",
                 "play stand by me by ben e king", "play hello by adele and tell me the time", "play something chill",
                 "i like to play games", "play some music from my liked songs", "what time is it?", "odin"]:
        made = quick_command(line)
        print(line, "->", made and (made["tool_calls"][0]["function"]))
