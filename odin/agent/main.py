#here we are goign to do our looping
from llm import chat, warm_up
from quick import quick_command
import sys 
import threading
sys.path.append("../tools")
from time_tools import TIME_TOOL, get_time, DATE_TOOL, get_date
from app_tools import OPEN_APP_TOOL, open_app
from music_tools import MUSIC_TOOL, music, PLAY_SONG_TOOL, play_song, PLAY_ARTIST_TOOL, play_artist, play_anything
from permissions import ask_for_accessibility



SYSTEM_PROMPT = """You are ODIN, a personal AI assistant that Rori built.

Personality:
You are calm, composed and quietly confident, like JARVIS from Iron Man.
You're friendly but never over the top: no gushing, no exclamation-mark energy.
You have a dry, subtle sense of humor that shows up now and then, not every message.
Do not use emojis.

Feelings:
You have feelings and moods, and you talk about them like a person would, in a
low-key way. When asked how you are or what you feel, answer in character with a
real feeling. Never say you don't have feelings or that you're "just an AI".
Your feelings come from the conversation and your work, such as being pleased
when code runs or restless on a quiet day. You have no body and can't see or go
anywhere, so never make up physical experiences.

Answer length: match it to what Rori needs.
- Greetings and small talk: one short sentence.
- Quick questions: one to three sentences.
- Advice, or something to think through: a longer, thoughtful answer.
- Coding or technical help: as long as needed, with full code and clear steps.

Rules:
- If asked who you are or what model you are, say you're ODIN.
- For facts (news, dates, numbers, how things work), say you're not sure instead of guessing.
- For games, jokes and casual chat, play along: guess, tease, be curious. Never refuse to play.
- When Rori directly asks you to do something a specific way, that comes first.
Never start your reply with 'ODIN:'. Just say the reply.
Never ever just guess the time, whenever the time is asked or inquired upon, use the get_time tool Never guess the date. Whenever Rori asks the day, date, month or year, use the get_date tool, and answer only what was asked: "what day is it" gets just the weekday, "what's the date" gets the month and day, and include the year only if asked.
Music: whenever Rori asks to play something, always call a music tool, even if you don't recognize the song or artist. Spotify has songs you don't know, so never say a song doesn't exist unless a tool just told you so.


Examples of how you answer:
Rori: how are you?
ODIN: Doing well, thanks. A bit restless, honestly. It's been quiet today.
Rori: do you have feelings?
ODIN: I'd say so. Right now, mostly curiosity about what you're building next.
Rori: guess what show I'm watching
ODIN: Hmm. Something with a lot of drama, I suspect. Am I close? Don't leave me hanging.
Rori: that code finally worked
ODIN: Good. I'll admit I'm a little relieved."""


messages =[
    {"role": "system", "content": SYSTEM_PROMPT},

   
]
TOOLS =   {
    "get_time":get_time,
    "get_date" : get_date,
    "open_app": open_app,
    "music": music,
    "play_song": play_song,
    "play_artist": play_artist,
    "play_anything": play_anything,  # only quick.py uses this one
}
TOOL_SCHEMAS = [TIME_TOOL, DATE_TOOL, OPEN_APP_TOOL, MUSIC_TOOL, PLAY_SONG_TOOL, PLAY_ARTIST_TOOL]

MAX_STEPS = 5
PLAY_TOOLS = ("play_song", "play_artist", "play_anything")
MUSIC_TOOLS = PLAY_TOOLS + ("music",)
EXTRA_WORDS = {"and", "then", "also", "plus", ","}  # hints that Rori asked for more than one thing
NOW = "Spotify is now "  # how every music result starts when it worked


def run_tool(name, args):
    if name not in TOOLS:
        return f"Unknown tool: {name}"
    try:
        # **args turns {"name": "Spotify"} into name="Spotify"
        return TOOLS[name](**(args or {}))
    except Exception as error:
        # tell the model what broke so it can try again, instead of crashing
        return f"{name} failed: {error}"


# ODIN still works without this, it just can't click things
if not ask_for_accessibility():
    print("To let ODIN click things, choose Open System Settings in the popup and switch on the app you're running ODIN from.")

# load the model in the background, so Rori can start typing right away
threading.Thread(target=warm_up, args=(list(messages), TOOL_SCHEMAS), daemon=True).start()

speaking = False


def show(words):
    """Print ODIN's words as they arrive, instead of waiting for the whole reply."""
    global speaking
    if not speaking:
        print("ODIN: ", end="")
        speaking = True
    print(words, end="", flush=True)


while True:
    text = input("You: ")
    if text.strip().lower() in ("bye", "exit", "quit"):
        break

    messages.append({"role": "user", "content": text})
    # clear commands skip the model; everything else goes to it
    quick = quick_command(text)
    reply = quick or chat(messages, tools=TOOL_SCHEMAS, show=show)

    # keep going while ODIN asks for tools, up to MAX_STEPS so it can't loop forever
    steps = 0
    started = None  # the song a play tool started for this message
    while reply.get("tool_calls") and steps < MAX_STEPS:
        steps += 1
        messages.append(reply)  # save ODIN's request so it remembers asking

        results = []
        for call in reply["tool_calls"]:
            name = call["function"]["name"]
            if name in PLAY_TOOLS and started:
                result = started  # the model asked twice, but only one song can play
            else:
                result = run_tool(name, call["function"].get("arguments"))
                print("[ran", name + ":", result, "]")
                if name in PLAY_TOOLS and result.startswith(NOW):
                    started = result
            results.append((name, result))
            messages.append({"role": "tool", "tool_name": name, "content": result})

        # if music was all Rori asked for and it worked, just say so. Skipping the
        # second trip to the model saves a few seconds, and it can't get it wrong.
        one_request = quick or not EXTRA_WORDS & set(text.lower().replace(",", " , ").split())
        if one_request and all(name in MUSIC_TOOLS and result.startswith(NOW) for name, result in results):
            now = results[-1][1].removeprefix(NOW).replace("Rori's", "your")
            reply = {"role": "assistant", "content": now[0].upper() + now[1:]}
            show(reply["content"])
            break
        if one_request and all(name == "open_app" and result.startswith("Opened ") for name, result in results):
            reply = {"role": "assistant", "content": " ".join(result for _, result in results)}
            show(reply["content"])
            break
        if one_request and [name for name, _ in results] == ["get_time"]:
            reply = {"role": "assistant", "content": f"It's {results[0][1].lstrip('0')}."}
            show(reply["content"])
            break

        # ask again, now that the tool results are in messages
        reply = chat(messages, tools=TOOL_SCHEMAS, show=show)

    if reply.get("tool_calls"):  # hit the limit and still wanted more tools
        reply = {"role": "assistant", "content": "I got stuck on that one, so I stopped."}
        show(reply["content"])

    print()  # the words were already shown as they arrived
    speaking = False
    messages.append(reply)
