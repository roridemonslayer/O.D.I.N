import re
from difflib import SequenceMatcher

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
    "skip": ["skip", "next", "skip this", "skip it", "skip this song", "skip the song", "next song", "change the song", "change song", "next one", "skip this one", "skip that", "skip to the next song", "play the next song"],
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
               "game", "games", "video", "youtube", "with", "for", "that", "this", "it",
               "popular", "similar", "another", "else", "same", "them", "him"}  # follow-ups about what's already playing
NOT_APPS = {"play", "tell", "skip", "pause", "stop", "what", "whats", "what's", "turn", "put", "then", "a", "an", "it", "that", "this"}
MY_LIKES = r"(?:my )?(?:likes|(?:liked|saved) (?:songs?|music|tracks?|playlist)|favou?rites)|my (?:liked|saved)"
LIKED = rf"(?:(?:that'?s|thats|that are|that i have|i have) )?(?:from|in|on|of|off|out of) (?:{MY_LIKES})"


COMMON = ["play", "music", "song", "songs", "some", "liked", "likes", "pause", "skip", "stop", "next", "open", "spotify"]


def fix_typo(word):
    """"muisc" -> "music". Only fixes swapped letters, so real names don't get changed."""
    for right in COMMON:
        if word[:1] + word[-1:] == right[0] + right[-1] and sorted(word) == sorted(right):
            return right
    return word


# words that commands are made of. Names of songs and artists are never changed to these
COMMAND_WORDS = ("play", "playing", "skip", "pause", "stop", "resume", "next", "previous", "music", "song", "songs", "track", "this", "that",
                 "what", "what's", "made", "wrote", "produced", "sings", "remove", "delete", "take", "unlike", "dislike", "like", "liked", "likes",
                 "save", "saved", "from", "open", "time", "date", "today", "similar", "something", "recommend", "current", "already")


def fix_command_word(word):
    """"trhis" -> "this", "remvoe" -> "remove". Leaves real endings alone, so "removed" doesn't turn into "remove"."""
    if len(word) < 3 or word in COMMAND_WORDS:
        return word

    def alike(right):
        if word[0] == right[0] and sorted(word) == sorted(right):
            return 1
        return SequenceMatcher(None, word, right).ratio()

    best = max(COMMAND_WORDS, key=alike)
    if alike(best) < 0.8 or word in (best + "s", best + "d", best + "ed", best + "r", best + "er", best + "ing"):
        return word
    return best


def quick_command(text):
    """A tool call if the message is a clear command, even with typos. Otherwise None."""
    words = text.lower().split()
    fixed = read_command(" ".join(fix_command_word(word.rstrip("?!.,")) for word in words))
    found = read_command(text)
    if found:
        # "play somethign similar" looks like a song called "somethign similar" until the typo is fixed
        guessed = found["tool_calls"][0]["function"]["name"] == "play_anything"
        still_a_name = fixed and fixed["tool_calls"][0]["function"]["name"] == "play_anything"
        if guessed and not still_a_name:
            return None if has_name(fixed) else fixed
        return found
    # only the first word is safe to fix when a name might follow, like "paly deftones"
    if words and fix_command_word(words[0]) != words[0]:
        found = read_command(" ".join([fix_command_word(words[0])] + words[1:]))
        if found:
            return found
    # a name in here may have been "fixed" into something else, so let the model read those
    return None if has_name(fixed) else fixed


def has_name(found):
    """True if a command has a song, artist, playlist or app name in it. "them" isn't one."""
    return bool(found) and any(key in ("name", "title", "artist") and value != "them"
                               for c in found["tool_calls"] for key, value in c["function"]["arguments"].items())


def read_command(text):
    """A tool call if the message is exactly a command ODIN knows, otherwise None."""
    said = text.lower().strip().rstrip("?!. ")
    said = " ".join(fix_typo(word) for word in said.split())
    said = re.sub(r"^(?:hey |hi |yo |ok |okay )?(?:odin)?[, ]*", "", said)
    # "actually remove it", "no can you play some music": the first word changes nothing
    said = re.sub(r"^(?:(?:actually|wait|nah|no|oh|um|uh|so|okay so|ok so)[, ]+)+", "", said)
    said = re.sub(r"^(?:(?:can|could|will|would) (?:you|u)|(?:you|u) can) (?:please |pls )?", "", said)
    said = re.sub(r"^(?:please|pls) | (?:please|pls|for me)$", "", said).strip()

    if said in PHRASES:
        return call(*PHRASES[said])
    # "play something similar to what you just played", "play another one like that"
    if re.fullmatch(r"(?:play|put on|give me|find(?: me)?|recommend(?: me)?|suggest) (?:me )?(?:something|some|songs?|music|stuff|more|another|one|a|an|(?:some|more|another|a) (?:songs?|music|stuff|one|track))(?: else)?"
                    r" (?:that'?s |thats )?(?:similar to|like) (?:what(?:'?s| is| was|ever)?(?: (?:u|you|i|we|it|is|was|are|were|r|just|currently|now))* (?:play|played|playing|heard|on)|(?:this|that|the) (?:last |current )?(?:one|song|track)|this|that|it)(?: (?:rn|now|right now|just now|before))?", said):
        return call("play_similar", {})
    if re.fullmatch(r"(?:no |wait )?(?:what|who)(?:'?s)?(?: (?:song|music|track))?(?:'?s| is| r| are)?(?: (?:u|you|this|it|spotify))?(?: currently| now)? playing"
                    r"(?: (?:rn|nr|now|right now|currently|on spotify))*|what(?:'?s| is) (?:this|the) song|what song is (?:this|it|on)(?: rn| right now)?|who(?:'?s| is)? (?:sings|singing) (?:this|it)(?: song)?|who(?:'?s| is) this (?:song )?by", said):
        return call("whats_playing", {})
    # "no what r u playing rn whats playing rn": the end of the message is clear enough
    if re.search(r"\b(?:what(?:'?s| is)|what (?:r|are) (?:u|you)) playing(?: rn| now| right now)?$|^what(?:'?s| is) the name of this song$", said):
        return call("whats_playing", {})
    if re.fullmatch(r"who (?:made|wrote|produced) (?:this|it|that)(?: (?:song|track|one))?", said):
        return call("song_credits", {})
    # "like this song" is a command, but "i like this song" is just talking
    this = r"(?:this|it|that|this one|(?:this|that|the|the current) (?:song|track))"
    if re.fullmatch(rf"(?:add|save|put) {this} (?:to|in|into|on) (?:{MY_LIKES})|(?:like|heart) (?:this|this one|(?:this|the|the current) (?:song|track))"
                    r"|save (?:this|the|the current) (?:song|track)", said):
        return call("like_current_song", {})
    if re.fullmatch(rf"(?:remove|take|delete) {this}(?: out)? (?:from|of) (?:{MY_LIKES})|(?:unlike|unheart|unsave) {this}"
                    rf"|(?:remove|take) (?:from|out of) (?:{MY_LIKES})|(?:remove|delete) {this}"
                    rf"|(?:take|get) {this} (?:off|out of) (?:{MY_LIKES})|(?:un-like|dislike) {this}", said):
        return call("unlike_current_song", {})
    # "play something similar", "recommend me songs like this"
    if re.fullmatch(r"(?:play|put on|recommend(?: me)?|suggest|give me|find(?: me)?|any) (?:something|some songs?|more|stuff|songs?|music|recommendations?|recs)"
                    r"(?: (?:similar|like (?:this|it|that)(?: one| song)?|similar to (?:this|it|that)(?: one| song)?))", said):
        return call("play_similar", {})
    if re.fullmatch(r"(?:give me |got |do you have |play |any )?(?:some |any )?(?:song |music )?(?:recommendations?|recs)(?: for me)?", said):
        return call("play_similar", {})
    # "is it in my liked songs already", "did i like this song"
    if re.fullmatch(rf"(?:is|r|are) {this} (?:already |even )?(?:in|on|one of) (?:{MY_LIKES})(?: already| yet)?|(?:did|have) i (?:already )?(?:like|liked|save|saved) {this}(?: already| yet)?"
                    rf"|is {this} (?:liked|saved)(?: already| yet)?", said):
        return call("is_liked", {})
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
    play = re.sub(r"^(?:now |what about |how about |ok now )(?:play )?(?=.*\b(?:popular|biggest|top|another|by (?:them|him|her))\b)", "play ", play)
    play = re.sub(r"^play (?:the|that) (?:song|track) ", "play ", play)
    whole_list = re.sub(r"^(?:shuffle|start|(?:i )?(?:wanna|want to) (?:hear|listen to)) ", "play ", play)
    if re.fullmatch(rf"play (?:(?:{ANY_SONG}|a random (?:song|one)|one) (?:from|in|on|of|off|out of) )?(?:{MY_LIKES})", whole_list) \
            or re.fullmatch(rf"play {ANY_SONG} (?:that )?(?:i|i've|ive) (?:liked|saved)", whole_list):
        return call("play_liked_songs", {})
    if found := re.fullmatch(r"play (?:my )?(?:liked|saved) (?:songs?|music|tracks?) (?:by|from) (.+)", play):
        return call("play_artist", {"artist": found[1], "liked_only": True})
    # "play my gym playlist", "play the playlist gym", "play todays top hits playlist on spotify"
    if found := re.fullmatch(r"play (?:my |the )?(?:playlist (?:called |named )?(.+?)|(.+?) playlist)( on spotify| from spotify|)", play):
        name = re.sub(r"^(?:public|spotify'?s?) ", "", found[1] or found[2])
        everywhere = bool(found[3]) or name != (found[1] or found[2])
        return call("play_playlist", {"name": name, **({"everywhere": True} if everywhere else {})})
    # "play frank ocean's second most popular song", "play the 3rd most popular song by sza"
    ranks = {"top": 1, "first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4, "fifth": 5, "5th": 5,
             "sixth": 6, "6th": 6, "seventh": 7, "7th": 7, "eighth": 8, "8th": 8, "ninth": 9, "9th": 9, "tenth": 10, "10th": 10}
    number = "|".join(ranks)
    if found := re.fullmatch(rf"play (.+?)(?:'s|s') ({number})(?: most popular| biggest| most played)? (?:song|track|hit)", play) \
            or re.fullmatch(rf"play (?:the |their )?({number})(?: most popular| biggest| most played)? (?:song|track|hit) (?:by|from) (.+)", play):
        artist, nth = (found[1], found[2]) if found[1] not in ranks else (found[2], found[1])
        if "most" in play or "biggest" in play or nth == "top":
            return call("play_artist", {"artist": artist, "rank": ranks[nth]})
    # "play the most popular song by sza", "play sza's most popular song"
    their = r"(?:them|him|her|this artist|that artist|the same artist|this person)"
    best = r"(?:most popular|biggest|most played|top)(?: (?:song|track|hit|one))?"
    if found := re.fullmatch(rf"play (?:the |their )?{best} (?:by|from|of) (.+)", play) or re.fullmatch(rf"play (.+?)(?:'s|s') {best}", play):
        return call("play_artist", {"artist": "them" if re.fullmatch(their, found[1]) else found[1], "rank": 1})
    # "play the most popular selena gomez song", or "the most selena gomez song" with the word left out
    if found := re.fullmatch(r"play (?:the )?(?:most popular|most played|biggest) (.+?) (?:song|track|hit)", play) \
            or re.fullmatch(r"play the most (?!recent|new|streamed|underrated|popular|played)(\S+ .+?) (?:song|track|hit)", play):
        return call("play_artist", {"artist": found[1], "rank": 1})
    # follow-ups with no name, like "play the most popular", are about the artist that's playing
    if found := re.fullmatch(rf"play (?:the |their |his |her )?(?:({number}) )?(?:most popular|biggest|most played|top)(?: (?:song|track|hit|one))?(?: (?:by|from|of) {their})?", play):
        return call("play_artist", {"artist": "them", "rank": ranks[found[1] or "first"]})
    if re.fullmatch(rf"play (?:(?:more|another|another one|(?:another|a different|some more|more) (?:songs?|track|music)|something else|something|{ANY_SONG}) (?:by|from|of) {their}|more {their})", play):
        return call("play_artist", {"artist": "them"})
    if re.fullmatch(r"play (?:another|a different)(?: (?:one|song|track))?|play something else", play):
        return call("music", {"action": "skip"})
    if play != said and " by " not in play:
        return None
    said = play

    if found := re.fullmatch(rf"play (?:{ANY_SONG} by |some )?(.+?) {LIKED}", said):
        if " by " not in found[1] and not re.fullmatch(ANY_SONG, found[1]):
            return call("play_artist", {"artist": found[1], "liked_only": True})
        return None
    if found := re.fullmatch(rf"play {ANY_SONG} by (.+)", said):
        return call("play_artist", {"artist": found[1]})
    if found := re.fullmatch(r"play (?:something else|another one|another song|more) by (.+)", said):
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
