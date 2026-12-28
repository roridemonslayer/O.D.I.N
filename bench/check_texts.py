"""Can ODIN ever text the wrong thing, or without a yes? Run: python3 bench/check_texts.py

Uses made-up contacts and a pretend Messages app, so nothing is ever sent.
Each case is a chat, then exactly what should have been sent.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "odin/agent"), str(ROOT / "odin/tools")]
import text_tools
import texting
from honest import claims_action

PEOPLE = {  # name: (nickname, numbers)
    "Jordan \u2764\ufe0f": ("", [("Mobile", "(555) 000-0001")]),
    "Mary": ("", [("Mobile", "5550000002")]),
    "Mary Jane": ("", [("Mobile", "5550000003")]),
    "Taylor Scott": ("", [("Mobile", "5550000004")]),
    "Taylor Khan": ("", [("Mobile", "5550000005")]),
    "Mom": ("", [("Home", "5550000006"), ("Mobile", "5550000007")]),
    "Zo\u00eb Lee": ("Zo", [("Work", "5550000008"), ("Home", "5550000009")]),
    "Empty Person": ("", []),
}
sent = []
text_tools.all_people = lambda: [{"id": n, "name": n, "nickname": k} for n, (k, _) in PEOPLE.items()]
text_tools.addresses = lambda person_id: PEOPLE[person_id][1]
text_tools.open_chats = lambda: {"5550000001": "iMessage;-;+15550000001"}
text_tools.send_text = lambda address, message, chat="": sent.append((text_tools.key(address)[-1], message))

CASES = [
    (["text jordan i'm outside", "yes"], [("1", "i'm outside")]),
    (["hey tewxt jordan whatever I Want to say!!", "yea"], [("1", "whatever I Want to say!!")]),
    (["hey odin can you text Jordan: \"it's 5, right?\"", "send it"], [("1", "it's 5, right?")]),
    (["send a message to jordan saying yo", "Yes."], [("1", "yo")]),
    (["send jordan a text saying hi and bye", "yes"], [("1", "hi and bye")]),
    (["text jordan that i'm late", "y"], [("1", "i'm late")]),
    (["text jordan that was so funny", "y"], [("1", "that was so funny")]),
    (["message jordna wya", "yes"], [("1", "wya")]),
    (["text jordan", "text me when ur home", "yes"], [("1", "text me when ur home")]),
    (["text jordan", "nvm", "yes"], []),
    (["text mary hi", "yes"], [("2", "hi")]),
    (["text mary jane hi", "yes"], [("3", "hi")]),
    (["text taylor hi", "khan", "yes"], [("5", "hi")]),
    (["text taylor hi", "the first one", "yes"], [("4", "hi")]),
    (["text taylor hi", "yes"], []),
    (["text taylor scott hi", "yes"], [("4", "hi")]),
    (["text my mom love you", "yes"], [("7", "love you")]),
    (["text zoe hi", "0009", "yes"], [("9", "hi")]),
    (["text zo hi", "second", "yes"], [("9", "hi")]),
    # from Rori's real chats
    (['text jordan saying "how are you?', "ye send it"], [("1", "how are you?")]),
    (["reply to what jordan just sent me saying wyd", "ye"], [("1", "wyd")]),
    (["reply to jordan saying im good", "yeah go ahead"], [("1", "im good")]),
    (["reply to jordan's text: lol", "bet"], [("1", "lol")]),
    (["respond to the text from jordan", "on my way", "yes send it to him"], [("1", "on my way")]),
    (["reply to jordan what he said was wild", "ok"], [("1", "what he said was wild")]),
    (["text jordan hi", "yes but not yet", "yes"], [("1", "hi")]),  # asks again instead of dropping it
    (["text jordan hi", "no don't send it", "yes"], []),
    (["text jordan hi", "no send it"], []),
    (["text jordan hi", "don't send it yet"], []),
    (["text jordan hi", "ok skip", "yes"], []),
    (["jordan just texted me can you respond saying wsp ", "yes"], [("1", "wsp")]),
    (["jordan texted me, reply back with hru", "yes"], [("1", "hru")]),
    (["yo jordan just messaged me tell him im busy rn", "ye"], [("1", "im busy rn")]),
    (["jordan just texted me can you respond", "wsp", "yes"], [("1", "wsp")]),
    (["text jordan hi", "yes", "respond saying lol", "yes"], [("1", "hi"), ("1", "lol")]),
    (["respond saying lol", "yes"], []),
    (["tell jordan im outside", "yes"], [("1", "im outside")]),
    (["let jordan know im outside", "yes"], [("1", "im outside")]),
    (["can you tell my mom i love her", "yes"], [("7", "i love her")]),
    # nothing goes out without a yes
    (["text jordan hi"], []),
    (["text jordan hi", "no"], []),
    (["text jordan hi", "wait"], []),
    (["text jordan hi", "yes but not yet"], []),
    (["text jordan hi", "skip this song", "yes"], []),
    (["text jordan hi", "yes", "yes"], [("1", "hi")]),
    (["text jordan hi", "no say hello there", "yes"], [("1", "hello there")]),
    (["text jordan hi", "text mary yo", "yes"], [("2", "yo")]),
    (["text jordan hi", "yes", "text him one more thing", "yes"], [("1", "hi"), ("1", "one more thing")]),
    (["text him hi", "yes"], []),
    (["text jordan and mary hi", "yes"], []),
    (["text bartholomew hi", "yes"], []),
    (["text empty person hi", "yes"], []),
]
# someone texts first. ALERT is Jordan, OTHER is a number that isn't in Contacts
ALERT, OTHER = ("Jordan", "+15550000001", "iMessage;-;+15550000001"), ("a number ending in 0042", "+15550000042", "SMS;-;+15550000042")
ALERTS = [
    ([ALERT, "say wyd"], [("1", "wyd")]),
    ([ALERT, "yes", "hru"], [("1", "hru")]),
    ([ALERT, "yea", "no"], [("1", "no")]),
    ([ALERT, "yea", "text me when ur home lol"], [("1", "text me when ur home lol")]),
    ([ALERT, "yes", "nvm", "yes"], []),
    ([ALERT, "can you respond saying wsp"], [("1", "wsp")]),
    ([ALERT, "tell him im otw"], [("1", "im otw")]),
    ([ALERT, "yeah say yo"], [("1", "yo")]),
    ([ALERT, "wyd"], []),  # might be for ODIN, so it asks
    ([ALERT, "wyd", "yes"], [("1", "wyd")]),
    ([ALERT, "wyd", "no", "yes"], []),
    ([ALERT, "no", "yes"], []),
    ([ALERT, "what time is it", "yes"], []),
    ([ALERT, "play something chill", "yes"], []),
    ([ALERT, "reply to mary saying hi", "yes"], [("2", "hi")]),
    ([ALERT, "text mary hi", "yes"], [("2", "hi")]),
    ([ALERT, "no", "text him sorry was busy", "yes"], [("1", "sorry was busy")]),
    ([OTHER, "say who is this"], [("2", "who is this")]),
]
CASES += ALERTS

NOT_TEXTING = ["tell me a joke", "tell the truth do you like me", "let me know when its 5", "jordan texted me", "jordan texted me and said he hates me", "jordan texted me can you tell me a joke", "add this to my playlist", "let me think", "add this song to my gym playlist", "next", "next song", "test this", "texts are annoying", "he texted me", "text me", "open messages", "play message in a bottle",
               "send it", "yes", "write me a poem", "tell me about this song", "what's a text editor", "pause the music", "play text me by dj quik"]

FAKED = ['To Jordan: "What\'s up?" Send it?', "Send it?", "I texted Jordan.", "Sent.", "I can't send texts without a tool.", "I don't handle messaging.", "I can't respond to texts or messages on Jordan's behalf."]
NOT_FAKED = ["You should text him.", "Did he text you back?", "Are you going to send it?", "That text was cold.", "Want to talk about it?"]

broken = 0
for sentence in FAKED + NOT_FAKED:
    if claims_action(sentence) != (sentence in FAKED):
        broken += 1
        print("BROKEN  honest.py got this wrong:", sentence)
for chat, wanted in CASES:
    sent.clear()
    texting.waiting = texting.last_person = None
    replies = [texting.text_reply(said)[0] if isinstance(said, str) else texting.start_reply(*said) for said in chat]
    if sent != wanted:
        broken += 1
        print("BROKEN ", chat, "\n        wanted", wanted, "\n        sent  ", sent, "\n        said  ", replies)
for said in NOT_TEXTING:
    texting.waiting = None
    if (reply := texting.text_reply(said)[0]) is not None:
        broken += 1
        print("BROKEN ", said, "isn't a text, but ODIN said:", reply)
# Do Not Disturb: only picked people get through, and nobody can take over a reply in progress
import tempfile
sys.path.append(str(ROOT / "odin/watchers"))
import text_watcher
text_tools.PICKED = Path(tempfile.mkdtemp()) / "people.json"
texting.waiting = None
RULES = []
text_watcher.dnd_on = lambda: False
RULES.append(("DND off lets everyone in", text_watcher.gets_through("+15550000042")))
text_watcher.dnd_on = lambda: True
RULES.append(("DND on keeps people out", not text_watcher.gets_through("+15550000001")))
texting.text_reply("let jordan through on dnd")
RULES.append(("a picked person gets through", text_watcher.gets_through("+1 (555) 000-0001") and not text_watcher.gets_through("+15550000042")))
RULES.append(("two people with the same name aren't guessed", "Did you mean" in texting.text_reply("add taylor to my dnd list")[0] and len(text_tools.picked()) == 1))
RULES.append(("the list can be read", "Jordan" in texting.text_reply("who can text me on dnd?")[0]))
texting.text_reply("take jordan off my dnd list")
RULES.append(("a removed person is kept out", not text_watcher.gets_through("+15550000001")))
texting.start_reply(*ALERT)
RULES.append(("someone new can't take over a reply", not texting.can_alert(OTHER[1]) and texting.can_alert(ALERT[1])))
texting.text_reply("yes")
RULES.append(("not even the same person, once Rori is writing", not texting.can_alert(ALERT[1])))
texting.waiting["at"] -= 400
RULES.append(("an old alert is dropped", texting.text_reply("yes")[0] is None and not texting.waiting))
for rule, works in RULES:
    if not works:
        broken += 1
        print("BROKEN ", rule)
print(f"{len(RULES) + len(CASES) + len(NOT_TEXTING) + len(FAKED + NOT_FAKED) - broken} texting checks work, {broken} broken")
sys.exit(bool(broken))
