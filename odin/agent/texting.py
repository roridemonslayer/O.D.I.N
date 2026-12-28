import re
import sys
import time
import unicodedata
from difflib import SequenceMatcher

sys.path.append("../tools")
import text_tools
from quick import quick_command
from text_tools import TextError

# "text jordan i'm outside" -> finds Jordan, reads the text back, and sends it only if Rori says yes.
# The words are always exactly what Rori typed. The model isn't involved, so it can't change them or send anything.

START = re.compile(r"\s*(?:(?:hey|hi|yo|ok|okay|actually|odin|please|pls|now)[, ]+)*(?:(?:can|could|will|would) (?:you|u) |i (?:wanna|want to|need to) )?(?:please |pls )?", re.I)
# "send a message to jordan", "send jordan a text"
SEND_TO = re.compile(r"(?:send|shoot|write) (?:a |an )?(?:new )?(?:text|message|msg|imessage|txt)(?: message)? to ", re.I)
SEND_NAME = re.compile(r"(?:send|shoot|write) (.+?) (?:a |an )(?:text|message|msg|imessage|txt)\b[:, ]*", re.I)
# "reply to jordan", "respond to what jordan just sent me", "reply to jordan's text"
REPLY = re.compile(r"(?:reply|respond|write back|text back)(?: back)? to (?:(what|whatever|the (?:last )?(?:text|message|msg)|that (?:text|message|msg))(?: that| from)? )?", re.I)
THEY_SENT = re.compile(r"(.+?)(?:'s (?:last )?(?:text|message|msg)| (?:just |recently )?(?:sent|texted|messaged|said|asked)(?: to)?(?: me)?(?: just now| rn)?)(?=$|[\s:,])", re.I | re.S)
# "jordan just texted me can you respond saying wsp": what happened first, then what to do about it
NEWS = re.compile(r"(?:(?:hey|yo|ok|okay|so|odin)[, ]+)*(.+?) (?:just |has |recently )*(?:texted|messaged|replied|responded|hit me up|hmu|sent me (?:a |another )?(?:text|message|msg))(?: to)?(?: me)?(?: back)?(?: just now| rn| again)?"
                  r"[\s,.!;:]+(?:(?:and|so|then|now|pls|please|can|could|will|would|you|u|i want (?:you|u) to|i wanna|i want to|i need to)[\s,]+)*"
                  r"(?:(?:respond|reply|write|text|message|say)(?: back)?(?: to)?(?: (?:him|her|them|it|that))?(?: back)?|tell (?:him|her|them))\b(?:\s+with\b)?(.*)", re.I | re.S)
# "respond saying wsp", with no name, means the last person
BACK = re.compile(r"(?:respond|reply|text back|write back)(?: back)?\s+(?:saying|with|and say)\s+(.+)", re.I | re.S)
TELL = re.compile(r"tell (?!me\b|us\b|him\b|her\b|them\b)(.+)", re.I | re.S)
LET_KNOW = re.compile(r"let (?!me\b|us\b)(.+?) know (?:that )?(.+)", re.I | re.S)
# words between the name and the text that aren't part of the text
LEAD_IN = re.compile(r"[\s:,\-]*(?:(?:back )?(?:saying|and say|to say|and tell (?:him|her|them))(?: that)?\b[\s:,]*|that (?=(?:i|i'?m|i'?ll|we|we're)\b))?", re.I)
# any mix of these is a yes: "ye send it", "yeah go ahead". One other word ("yes but later") and it isn't
YES_WORDS = (r"(?:y|ye+s*|yse|yea+h*|ya+h*|yep|yup|yuh|sure|ok|okay|k|bet|alright|perfect|looks good|for sure|please|pls|now|go for it|go ahead|go|do it"
             r"|send(?: (?:it|that|this|the text))?(?: to (?:him|her|them))?)")
YES = re.compile(rf"{YES_WORDS}(?:[\s,.!]+{YES_WORDS})*", re.I)
NO_WORDS = r"(?:n|no+|nah+|nope|cancel(?: it| that)?|stop|wait|don'?t(?: send(?: (?:it|that))?)?|never ?mind|nvm|forget it)"
NO = re.compile(rf"{NO_WORDS}(?:[\s,.!]+{NO_WORDS})*", re.I)
UNCLEAR = re.compile(rf"{YES_WORDS}\b|.*\bsend\b", re.I)
CHANGE = re.compile(r"(?:(?:no|nah|wait|actually)[, ]+)*(?:change it to|make it say|make it|say|change it so it says)[: ]+(.+)", re.I | re.S)
ORDER = {"1": 0, "first": 0, "1st": 0, "2": 1, "second": 1, "2nd": 1, "3": 2, "third": 2, "3rd": 2, "4": 3, "fourth": 3, "4th": 3}

# answers to "Want to reply?" that already have the reply in them: "say wyd", "tell him im busy"
SAY = re.compile(rf"(?:{YES_WORDS}[\s,.!]+)*(?:say|(?:reply|respond)(?: with)?(?! to\b| with\b| back\b)|tell (?:him|her|them)|text (?:him|her|them)(?: back)?)[:,]?\s+(.+)", re.I | re.S)
FOR_ODIN = re.compile(r"(?:hey |ok |okay )?(?:odin|play|put on|open|skip|pause|add|remove|delete|make)\b", re.I)
# who gets through when Do Not Disturb is on
DND = r"(?:my |the )?(?:dnd|do not disturb|vip)(?: list)?"
WHEN = r"(?: (?:on|during|when|while|if|in|with|even)\b.*(?:dnd|do not disturb).*)?"
LET_IN = re.compile(rf"(?:let|allow) (.+?) (?:through|thru|text me|to text me){WHEN}|(?:add|put) (.+?) (?:to|on) {DND}", re.I)
KEEP_OUT = re.compile(rf"(?:don'?t let|stop letting) (.+?) (?:through|thru|text me){WHEN}|(?:remove|take|delete) (.+?) (?:from|off|off of) {DND}", re.I)
WHO = re.compile(rf"who (?:can|is allowed to|gets?) (?:text me|get through|gets? through|through|reach me){WHEN}|who'?s? (?:is )?on {DND}|(?:show(?: me)?|what'?s|whats) {DND}", re.I)

FRESH = 300  # seconds. After this, "yes" probably isn't about that text anymore
NEXT_ALERT = 60  # seconds before someone else's text can take over an alert Rori ignored

waiting = None  # the text that hasn't been sent yet
last_person = None  # so "text them ..." works after texting someone


def plain(text):
    """"Zoë ❤️" -> "zoe", so names match however they're typed."""
    text = unicodedata.normalize("NFD", text.lower().replace("\u2019", "'"))
    return " ".join("".join(c for c in text if c.isalnum() or c.isspace()).split())


def read_request(text):
    """What comes after "text" or "message", like "jordan i'm outside". None if this isn't about texting someone."""
    if found := NEWS.fullmatch(text.strip()):
        who = "them" if plain(found[1]) in ("he", "she", "they", "someone") else found[1]
        return f"{who}: {found[2].strip()}".strip()
    rest = text[START.match(text).end():]
    if found := BACK.fullmatch(rest.strip()):
        return f"them: {found[1]}"
    if found := SEND_TO.match(rest):
        return rest[found.end():].strip()
    if found := SEND_NAME.match(rest):
        return f"{found[1]}: {rest[found.end():]}".strip()
    if found := REPLY.match(rest):
        rest = rest[found.end():].strip()
        # "jordan just sent me saying wyd" -> "jordan: saying wyd"
        who = THEY_SENT.match(rest) if found[1] or re.match(r"\S+'s ", rest) else None
        return f"{who[1]}: {rest[who.end():]}".strip() if who else rest
    first, _, after = rest.partition(" ")
    first = first.lower()
    # "tewxt" is close enough. "texts" and "texted" are just talking about texts
    is_text = first in ("text", "message", "msg", "txt") or (first not in ("texts", "texted", "texty") and SequenceMatcher(None, first, "text").ratio() >= 0.85)
    if not is_text or not after.strip() or re.match(r"(?:me|messages?|is|was|are|from|about)\b", after.strip(), re.I):
        return None
    return after.strip()


def tell_request(text):
    """"tell jordan im outside" or "let jordan know im outside", but only if Jordan is really in Contacts."""
    rest = text[START.match(text).end():].strip()
    found = LET_KNOW.fullmatch(rest) or TELL.fullmatch(rest)
    if not found or quick_command(text):
        return None
    request = f"{found[1]}: {found[2]}" if found.re is LET_KNOW else found[1]
    people, _, _, guessed = split_name(re.sub(r"^my ", "", request, flags=re.I), text_tools.all_people())
    return request if people and not guessed else None


def split_name(request, people):
    """Work out where the name stops and the text starts, by checking Contacts.
    Returns (people who match, the text, the name as typed, whether it had to guess)."""
    words = list(re.finditer(r"\S+", request))
    limit = next((i for i, w in enumerate(words) if w[0][-1] in ":,"), 3) + 1  # "jordan: hi" ends the name for sure
    names = [(person, plain(person["name"]), plain(person["nickname"])) for person in people]

    def rest(count):
        return request[words[count - 1].end():]

    # the longest name wins, so "text mary jane hi" finds Mary Jane and not Mary
    for count in range(min(limit, len(words), 4), 0, -1):
        typed = plain(request[:words[count - 1].end()])
        if not typed:
            continue
        exact = [p for p, name, nickname in names if typed in (name, nickname)]
        found = exact or [p for p, name, nickname in names if f" {typed} " in f" {name} " or f" {typed} " in f" {nickname} "]
        if found:
            return found, rest(count), typed, False
    # nothing matched, so it may be a typo: "jordna"
    typed = plain(words[0][0])
    if len(typed) >= 4:
        def closeness(name):
            return max((SequenceMatcher(None, typed, part).ratio() for part in name.split()[:1]), default=0)
        scores = [(max(closeness(name), closeness(nickname)), p) for p, name, nickname in names]
        best = max((score for score, _ in scores), default=0)
        if best >= 0.8:
            return [p for score, p in scores if score == best], rest(1), typed, True
    return [], "", typed, False


def clean_message(text):
    text = text[LEAD_IN.match(text).end():].strip()
    if len(text) > 1 and text[0] + text[-1] in ('""', "\u201c\u201d"):
        text = text[1:-1]
    # Rori opened a quote and never closed it
    if sum(text.count(mark) for mark in '"\u201c\u201d') == 1:
        text = text.strip('"\u201c\u201d')
    return text.strip()


def listed(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " or " + names[-1]


def pick(said, options):
    """Which option Rori means: "the second one", or part of its name."""
    words = plain(said).split()
    # numbers first compare to the end of a phone number, like 4567
    found = [o for o in options if words and all(w in plain(o["label"]).split() for w in words)]
    if len(found) == 1:
        return found[0]
    places = [ORDER[w] for w in words if w in ORDER]
    if len(places) == 1 and len(words) <= 3 and places[0] < len(options):
        return options[places[0]]
    return None


def next_question():
    """Ask for whatever is still missing. The last question is always whether to send it."""
    global waiting
    w = waiting
    if "person" not in w:
        if len(w["people"]) > 1:
            names = [p["name"] or p["nickname"] for p in w["people"]]
            if len(set(names)) == len(names):
                if len(names) > 4:
                    waiting = None
                    return f"You have {len(names)} contacts that match {w['typed']}. Say it again with their last name."
                w["options"], w["asking"] = [{"label": n, "value": p} for n, p in zip(names, w["people"])], "person"
                return f"Which one: {listed(names)}?"
            if len(set(names)) > 1:
                waiting = None
                return f"A few contacts match {w['typed']}: {listed(sorted(set(names)))}. Say it again with the full name."
        # the same person can be saved twice, so put their numbers together
        w["person"] = w["people"][0]
        w["ids"] = [p["id"] for p in w["people"]]
    name = w["person"]["name"] or w["person"]["nickname"]
    if "address" not in w:
        found = {}
        for person_id in w.get("ids") or [w["person"]["id"]]:
            for label, address in text_tools.addresses(person_id):
                found.setdefault(text_tools.key(address), (label, address))
        if not found:
            waiting = None
            return f"{name} is in your contacts, but without a phone number or email."
        w["chats"] = text_tools.open_chats()
        # with more than one number, use the one Rori already texts, then the mobile one
        best = [k for k in found if k in w["chats"]] or [k for k, (label, _) in found.items() if re.search("mobile|iphone", label, re.I)] or list(found)
        w["many"] = len(found) > 1
        if len(best) > 1:
            w["options"], w["asking"] = [{"label": found[k][1] if "@" in k else k[-4:], "value": found[k][1]} for k in best], "address"
            return f"{name} has a few numbers. Which one: {listed([o['label'] if '@' in o['label'] else 'the one ending in ' + o['label'] for o in w['options']])}?"
        w["address"] = found[best[0]][1]
    if not w["message"]:
        w["asking"] = "message"
        return f"What do you want to say to {name}?"
    w["asking"] = "send"
    guess = f"I don't see {w['typed']} in your contacts, but I found {name}. " if w.get("guessed") else ""
    number = f" at {w['address'] if '@' in w['address'] else 'the number ending in ' + text_tools.key(w['address'])[-4:]}" if w.get("many") else ""
    return f"{guess}To {name}{number}: \"{w['message']}\" Send it?"


def can_alert(address):
    """False while Rori is in the middle of texting someone, so a reply can't go to the wrong person."""
    w = waiting
    if not w:
        return True
    age = time.time() - w["at"]
    same = text_tools.key(w.get("address", "")) == text_tools.key(address)
    return age > FRESH or (w["asking"] == "reply" and (same or age > NEXT_ALERT))


def start_reply(name, address, chat):
    """Someone texted, and ODIN just asked if Rori wants to reply."""
    global waiting, last_person
    last_person = {"person": {"id": None, "name": name, "nickname": ""}, "address": address, "chats": {text_tools.key(address): chat}}
    waiting = {**last_person, "message": "", "asking": "reply", "at": time.time()}


def answer_alert(text):
    """What Rori says after "Want to reply?". None if it isn't about the reply."""
    global waiting
    said = text.strip().rstrip(".! ").replace("\u2019", "'")
    name = waiting["person"]["name"]
    if YES.fullmatch(said):
        waiting["asking"] = "reply_text"
        return f"What do you want to say to {name}?"
    if NO.fullmatch(said):
        waiting = None
        return "Okay."
    if found := SAY.fullmatch(text[START.match(text).end():].strip()):
        waiting["message"] = clean_message(found[1])
        return send()  # Rori said what to say and who it's for is clear, so there's nothing left to ask
    if read_request(text) or quick_command(text) or FOR_ODIN.match(text.strip()):
        return None
    # "wyd" could be for them or for ODIN
    waiting.update(message=text.strip(), asking="send")
    return f"Send \"{waiting['message']}\" to {name}?"


def dnd_reply(text):
    """"let jordan through on dnd", "take jordan off my dnd list", "who can text me on dnd". None if it's not about that."""
    said = text[START.match(text).end():].strip().rstrip("?!. ").replace("\u2019", "'")
    people = text_tools.picked()
    if WHO.fullmatch(said):
        if not people:
            return "Nobody gets through on Do Not Disturb yet. To add someone, say: let Jordan through on dnd."
        return f"On Do Not Disturb, I'll only tell you about texts from {listed([p['name'] for p in people]).replace(' or ', ' and ')}."
    found = KEEP_OUT.fullmatch(said) or LET_IN.fullmatch(said)
    if not found:
        return None
    typed = plain(re.sub(r"^my ", "", found[1] or found[2], flags=re.I))
    if typed in ("this", "it", "that", "me", "this song"):
        return None
    if found.re is KEEP_OUT:
        out = [p for p in people if f" {typed} " in f" {plain(p['name'])} "]
        if len(out) != 1:
            return f"{typed} isn't on your Do Not Disturb list." if not out else f"Which one: {listed([p['name'] for p in out])}? Say it again with the full name."
        text_tools.save_picked([p for p in people if p is not out[0]])
        return f"Okay, {out[0]['name']} won't get through on Do Not Disturb."
    match, rest, _, guessed = split_name(typed, text_tools.all_people())
    names = sorted({p["name"] or p["nickname"] for p in match})
    if not names or rest.strip():
        return f"I couldn't find {typed} in your contacts, so I didn't add anyone."
    if len(names) > 1 or guessed:
        return f"Did you mean {listed(names)}? Say it again with the full name."
    keys = sorted({text_tools.key(address) for p in match for _, address in text_tools.addresses(p["id"])})
    if not keys:
        return f"{names[0]} is in your contacts, but without a phone number or email."
    text_tools.save_picked([p for p in people if p["name"] != names[0]] + [{"name": names[0], "keys": keys}])
    return f"Done. When Do Not Disturb is on, I'll still tell you if {names[0]} texts."


def send():
    global waiting, last_person
    w, waiting = waiting, None  # cleared first, so one yes can never send twice
    name = w["person"]["name"] or w["person"]["nickname"]
    chat = w["chats"].get(text_tools.key(w["address"]), "")
    try:
        text_tools.send_text(w["address"], w["message"], chat)
    except TextError as error:
        if "in time" in str(error):
            return f"Messages took too long, so I don't know if that went to {name}. Check Messages before you send it again."
        return f"That didn't send. {error}"
    last_person = {"person": w["person"], "address": w["address"], "chats": w["chats"]}
    if not chat:
        return f"I gave it to Messages for {name}. You haven't texted them from this Mac before, so check that it went through."
    return f"Sent to {name}."


def text_reply(text):
    """What ODIN says if this message is about texting someone.
    Returns (reply or None, note). None means it's about something else. The note says if a waiting text was dropped."""
    global waiting
    note = ""
    try:
        if waiting and waiting["asking"] in ("reply", "reply_text"):
            if time.time() - waiting["at"] > FRESH:
                waiting = None
            elif waiting["asking"] == "reply":
                if reply := answer_alert(text):
                    return reply, ""
                waiting = None  # Rori asked for something else, and nothing was being sent
            elif re.fullmatch(r"(?:cancel|never ?mind|nvm|forget it)[.! ]*", text.strip(), re.I):
                waiting = None
                return "Okay, I won't reply.", ""
            else:
                waiting["message"] = text.strip()  # exactly what Rori typed
                return send(), ""
        if reply := dnd_reply(text):
            note, waiting = ("I didn't send that text." if waiting else ""), None
            return reply, note
        request = read_request(text) or tell_request(text)
        # "text" could be the start of what Rori wants to say, so an answer to "what do you want to say" comes first
        if waiting and waiting["asking"] == "message":
            if NO.fullmatch(plain(text)):
                waiting = None
                return "Okay, I won't text them.", ""
            if text.strip():
                waiting["message"] = clean_message(text) or text.strip()
                return next_question(), ""
        elif waiting and not request:
            said = text.strip().rstrip(".! ").replace("\u2019", "'")
            if waiting["asking"] == "send" and YES.fullmatch(said):
                return send(), ""
            if NO.fullmatch(said):
                waiting = None
                return "Okay, I didn't send it.", ""
            if waiting["asking"] == "send" and (found := CHANGE.fullmatch(text.strip())):
                waiting["message"] = clean_message(found[1])
                return next_question(), ""
            if waiting["asking"] == "send" and len(said.split()) <= 5 and UNCLEAR.match(said) and not quick_command(text):
                return "Was that a yes? Say yes to send it, or no to cancel.", ""
            if waiting["asking"] in ("person", "address") and (choice := pick(text, waiting["options"])):
                waiting[waiting["asking"]] = choice["value"]
                return next_question(), ""
        if waiting:  # Rori moved on, so a later "yes" must not send this
            waiting, note = None, "I didn't send that text."
        if not request:
            return None, note

        first, _, after = request.partition(" ")
        if plain(first) in ("him", "her", "them"):
            if not last_person:
                return "Who do you want to text? Say it with their name, like: text Jordan I'm outside.", note
            waiting = {**last_person, "message": clean_message(after), "asking": None, "at": time.time()}
            return next_question(), note
        else:
            everyone = text_tools.all_people()
            people, message, typed, guessed = split_name(request, everyone)
            if not people and re.match(r"my ", request, re.I):  # "text my mom"
                people, message, typed, guessed = split_name(request[3:], everyone)
            if not people:
                return f"I couldn't find {typed or 'that name'} in your contacts, so I didn't text anyone.", note
            other = re.match(r"[\s,]*and (\S.*)", message, re.I | re.S)
            if other and not LEAD_IN.match(message)[0].strip() and split_name(other[1], everyone)[0] and not split_name(other[1], everyone)[3]:
                return "I can only text one person at a time. Who's first?", note
        waiting = {"people": people, "message": clean_message(message), "typed": typed, "guessed": guessed, "asking": None, "at": time.time()}
        return next_question(), note
    except TextError as error:
        waiting = None
        return f"{error} Nothing was sent.", note
