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
    "date": ("get_date", {}),
}
SAME_AS = {
    "skip": ["skip", "next", "skip this", "skip it", "skip this song", "skip the song", "next song", "change the song", "change song", "play the next song"],
    "pause": ["pause", "stop", "pause it", "pause the music", "pause music", "stop the music", "stop music", "pause this", "pause the song",
              "turn the music off", "turn off the music", "turn it off"],
    "resume": ["play", "resume", "unpause", "keep playing", "play music", "play some music", "play the music", "resume the music",
               "turn the music back on", "turn it back on", "turn the music on"],
    "previous": ["previous", "go back", "previous song", "last song", "play the last song", "play the last one", "play the previous one", "play the previous song"],
    "time": ["what time is it", "what's the time", "whats the time", "time"],
    "date": ["what day is it", "what day is it today", "what's today", "whats today", "what's the date", "whats the date",
             "what is the date", "what's the date today", "whats the date today", "what's today's date", "whats todays date"],
}
PHRASES = {phrase: EXACT[name] for name, phrases in SAME_AS.items() for phrase in phrases}

# words that mean "any song", not a real title
ANY_SONG = r"(?:some |a |any )?(?:songs?|music|something|anything|stuff|tracks?)"
NEEDS_MODEL = {"something", "anything", "music", "song", "songs", "playlist", "album", "my", "liked", "from", "like",
               "game", "games", "video", "youtube", "with", "for", "that", "this", "it"}
NOT_APPS = {"play", "tell", "skip", "pause", "stop", "what", "whats", "what's", "turn", "put", "then", "a", "an", "it", "that", "this"}
MY_LIKES = r"(?:my )?(?:likes|(?:liked|saved) (?:songs?|music|tracks?|playlist)|favou?rites)|my (?:liked|saved)"
LIKED = rf"(?:from|in|on|of|off|out of) (?:{MY_LIKES})"


def quick_command(text):
    """A tool call if the message is a clear command, otherwise None."""
    said = text.lower().strip().rstrip("?!. ")
    said = re.sub(r"^(?:hey |hi |yo |ok |okay )?(?:odin)?[, ]*", "", said)
    said = re.sub(r"^(?:(?:can|could|will|would) (?:you|u)|(?:you|u) can) (?:please |pls )?", "", said)
    said = re.sub(r"^(?:please|pls) | (?:please|pls|for me)$", "", said).strip()

    if said in PHRASES:
        return call(*PHRASES[said])
    if found := re.fullmatch(r"open (?:up )?(.+)", said):
        # "open notes and calculator" is two apps, "open notes and play hello" isn't
        apps = [re.sub(r"^(?:open|my|the) ", "", part) for part in re.split(r",? and |, ?", found[1])]
        if all(app and len(app.split()) <= 3 and app.split()[0] not in NOT_APPS for app in apps):
            return calls([("open_app", {"name": app}) for app in apps])
        return None
    # "shh i'm on a call, cut the music" has a reason first, so only read the last part
    last = said.split(", ")[-1]
    if re.fullmatch(r"(?:cut|kill|stop|pause|mute|turn off|shut off) (?:the |this |my )?music(?: (?:off|real quick|for a (?:sec|second|bit|minute|min)|now))?"
                    r"|turn (?:the |this |my )?music off(?: for a (?:sec|second|bit|minute|min))?", last) and " and " not in said:
        return call("music", {"action": "pause"})
    if re.search(r"\b(?:and|then|also|plus)\b|,", said):
        return None  # might be two requests, so let the model read it

    # "put on" and "throw on" mean play, but "put on a timer" doesn't, so they need more than a name
    play = re.sub(r"^(?:put|throw) on ", "play ", said)
    play = re.sub(r"^play (?:the|that) (?:song|track) ", "play ", play)
    whole_list = re.sub(r"^(?:shuffle|start|(?:i )?(?:wanna|want to) (?:hear|listen to)) ", "play ", play)
    if re.fullmatch(rf"play (?:(?:{ANY_SONG}|a random (?:song|one)|one) (?:from|in|on|of|off|out of) )?(?:{MY_LIKES})", whole_list) \
            or re.fullmatch(rf"play {ANY_SONG} (?:that )?(?:i|i've|ive) (?:liked|saved)", whole_list):
        return call("play_liked_songs", {})
    if found := re.fullmatch(r"play (?:my )?(?:liked|saved) (?:songs?|music|tracks?) (?:by|from) (.+)", play):
        return call("play_artist", {"artist": found[1], "liked_only": True})
    if play != said and " by " not in play:
        return None
    said = play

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
    if found := re.fullmatch(r"play (.+)", said):
        # "play deftones" is clear, but "play something chill" needs the model
        if not set(found[1].split()) & NEEDS_MODEL:
            return call("play_anything", {"name": found[1]})
    return None


def calls(tools):
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": n, "arguments": a}} for n, a in tools]}


def call(name, args):
    return calls([(name, args)])


if __name__ == "__main__":
    for line in ["skip", "Hey ODIN, can you skip?", "pause the music", "play songs by future", "play some deftones",
                 "can you play some deftones from my liked songs?", "play digital bath by deftones", "play some music",
                 "play stand by me by ben e king", "play hello by adele and tell me the time", "play something chill",
                 "i like to play games", "play deftones", "play the weeknd", "play my playlist", "play a game with me", "open notes", "open calculator and notes", "open notes and play hello", "open notes and tell me the time", "open up my calendar", "play some music from my liked songs", "what time is it?", "odin"]:
        made = quick_command(line)
        print(line, "->", made and [c["function"] for c in made["tool_calls"]])
