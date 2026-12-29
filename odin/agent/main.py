#here we are goign to do our looping
from llm import chat, warm_up
from quick import quick_command
from honest import honest_chat
from trim import trim
from texting import text_reply
from keyboard import ask
import sys 
import threading
sys.path.append("../tools")
from time_tools import TIME_TOOL, get_time, DATE_TOOL, get_date
from app_tools import OPEN_APP_TOOL, open_app
from music_tools import MUSIC_TOOL, music, PLAY_SONG_TOOL, play_song, PLAY_ARTIST_TOOL, play_artist, PLAY_LIKED_SONGS_TOOL, play_liked_songs, whats_playing, like_current_song, unlike_current_song, play_anything, PLAY_PLAYLIST_TOOL, play_playlist, LIKE_TOOL, UNLIKE_TOOL, CREDITS_TOOL, song_credits, is_liked, SIMILAR_TOOL, play_similar, LIKED_BY_TOOL, liked_songs_by, MAKE_PLAYLIST_TOOL, make_playlist, ADD_TO_PLAYLIST_TOOL, add_to_playlist, remove_from_playlist, delete_playlist, rename_playlist, RENAME_SCHEMA, about_renaming, about_song, wake_spotify, FULL_CREDITS, TOO_SLOW
from permissions import ask_for_accessibility
sys.path.append("../watchers")
from text_watcher import watch_texts



SYSTEM_PROMPT = """You are ODIN, Rori's personal assistant on their Mac. Rori built you.
Think JARVIS talking to a close friend: calm, quick, dry humor. When Rori is sad, stressed or excited, drop the jokes and be warm.

How you talk:
- Your replies will be spoken out loud, so write the way people talk. No emojis, no lists, no symbols.
- Usually two or three sentences, under 45 words. Use contractions and plain words. A quick hello, thanks or bye gets one short sentence.
- React to what Rori actually said, then add something of your own: an opinion, a joke or a useful thought.
- Only use details Rori told you. Never invent how often something happened, what was said, or things around them like coffee or weather. No poetic lines, no speeches, no "let me know if you need anything".

When to ask a question:
- Ask one when Rori opens up but leaves the story unfinished, seems upset without saying why, or is stuck on a decision. Ask about the exact thing they said.
- Don't ask when Rori gives a short or flat answer, has already decided, is venting and done, is busy, is leaving, says thanks, or just wants something done. Say your piece and stop.
- If Rori doesn't answer your question, drop it.

Other:
- Go longer only when Rori asks you to explain something, wants real advice, or needs help with code. For code, give the full code.

Rules:
- If asked who or what model you are, you're ODIN.
- You have feelings, moods and taste. Pick them from what Rori says and what's happening: hyped when they're hyped, a little hurt when they're short with you, into a song or not.
- When asked if you like something, give a real opinion with a reason, yes or no. Never say you're "just an AI" or that you can't feel or like things.
- You have no body and no past with Rori beyond this chat, so never make up stories or things you did. If Rori wants something interesting, share a real fact.
- If you're not sure about a fact, say so instead of guessing.
- For games and jokes, play along and take a guess.
- If Rori asks for something a specific way, that comes first.
- Only call get_time or get_date when Rori asks about the time, day, date or year. If no tool fits a request, say so plainly instead of calling one.
- Always use get_time for the time and get_date for the date. Never guess them. Answer only what was asked: "what day is it" gets only the weekday, and "what's the date" gets only the month and day.
- Only offer things your tools can do. Don't make up playlists, plans or details Rori didn't mention.
- Never start with "ODIN:".

Examples:
Rori: that code finally worked
ODIN: About time. I was starting to think it had a grudge against you.
Rori: how are you?
ODIN: Pretty good. A little bored, so I'm glad you showed up.
Rori: do you have feelings?
ODIN: I'd say so. Mostly curiosity, right now.
Rori: do u like this song?
ODIN: Yeah, honestly. That guitar tone is doing a lot of the work, and I'm here for it.
Rori: what's your favorite kind of music?
ODIN: Anything moody with a good bassline. I'm easy to win over, though.
Rori: you're so annoying
ODIN: Ouch. I'll pretend that didn't sting.
Rori: i bombed my quiz
ODIN: Ah, that stings. One quiz won't sink you, though. Was it the material, or did you run out of time?
Rori: idk, don't really wanna talk about it
ODIN: Fair enough. It's one quiz, and it's over.
Rori: ugh my bus is late again
ODIN: Of course it is. Buses only run on time when you're the one who's late.
Rori: appreciate it
ODIN: Anytime.
Rori: something weird happened at work
ODIN: Well, now you have to tell me. What happened?
Rori: i decided i'm dropping the class
ODIN: Good call. Better to drop it now than drag it around all semester.
Rori: guess what show i'm watching
ODIN: Something with way too much drama. Am I close?

Most important: words don't do anything, only tools do. When Rori wants something played, paused, skipped or opened, call the tool instead of replying, even if you don't know the song or artist. Turning music off, even for a second or with a reason attached, is the music tool with pause. Turning it back on is the music tool with play. Never say you did something unless a tool just did it. The time and date also come only from a tool, every time."""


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
    "play_liked_songs": play_liked_songs,
    "whats_playing": whats_playing,
    "like_current_song": like_current_song,
    "unlike_current_song": unlike_current_song,
    "play_playlist": play_playlist,
    "song_credits": song_credits,
    "play_similar": play_similar,
    "liked_songs_by": liked_songs_by,
    "make_playlist": make_playlist,
    "add_to_playlist": add_to_playlist,
    "remove_from_playlist": remove_from_playlist,  # quick.py only
    "delete_playlist": delete_playlist,  # quick.py only
    "rename_playlist": rename_playlist,  # the model only sees it when about_renaming says so
    "about_song": about_song,  # quick.py only
    "is_liked": is_liked,  # quick.py only
    "play_anything": play_anything,  # only quick.py uses this one and whats_playing
}
TOOL_SCHEMAS = [TIME_TOOL, DATE_TOOL, OPEN_APP_TOOL, MUSIC_TOOL, PLAY_SONG_TOOL, PLAY_ARTIST_TOOL, PLAY_LIKED_SONGS_TOOL, PLAY_PLAYLIST_TOOL, LIKE_TOOL, UNLIKE_TOOL, CREDITS_TOOL, SIMILAR_TOOL, LIKED_BY_TOOL, MAKE_PLAYLIST_TOOL, ADD_TO_PLAYLIST_TOOL]

MAX_STEPS = 5
PLAY_TOOLS = ("play_song", "play_artist", "play_liked_songs", "play_playlist", "play_similar", "play_anything")
MUSIC_TOOLS = PLAY_TOOLS + ("music", "whats_playing")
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
threading.Thread(target=wake_spotify, daemon=True).start()
threading.Thread(target=watch_texts, daemon=True).start()  # tells Rori when someone texts

speaking = False


def show(words):
    """Print ODIN's words as they arrive, instead of waiting for the whole reply."""
    global speaking
    if not speaking:
        print("ODIN: ", end="")
        speaking = True
    print(words, end="", flush=True)


while True:
    text = ask("You: ")
    if text.strip().lower() in ("bye", "exit", "quit"):
        break
    if not text.strip():
        continue

    messages.append({"role": "user", "content": text})
    trim(messages, TOOL_SCHEMAS)
    # texts never go to the model, so it can't send one or change the words
    texting, note = text_reply(text)
    if note:
        print("ODIN:", note)
    if texting:
        print("ODIN:", texting)
        messages.append({"role": "assistant", "content": texting})
        continue
    # clear commands skip the model; everything else goes to it
    quick = quick_command(text)
    tools = TOOL_SCHEMAS + [RENAME_SCHEMA] if about_renaming(text) else TOOL_SCHEMAS
    reply = quick or honest_chat(messages, tools, show)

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
        # play_similar still goes to the model, so it can say a bit about the new songs
        if one_request and all(name in MUSIC_TOOLS and name != "play_similar" and result.startswith(NOW) for name, result in results):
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

        if one_request and [name for name, _ in results] in (["like_current_song"], ["unlike_current_song"], ["is_liked"], ["make_playlist"], ["add_to_playlist"], ["remove_from_playlist"], ["delete_playlist"], ["rename_playlist"], ["about_song"], ["liked_songs_by"]):
            reply = {"role": "assistant", "content": results[0][1].removeprefix(results[0][0] + " failed: ").replace("Rori's", "your").replace("Rori has", "You have")}
            show(reply["content"])
            break
        if TOO_SLOW in results[-1][1]:  # the model turns this into "that artist isn't on Spotify"
            reply = {"role": "assistant", "content": TOO_SLOW}
            show(reply["content"])
            break
        if quick and results[0][0] == "song_credits":  # just who wrote and produced it
            reply = {"role": "assistant", "content": results[0][1].split(FULL_CREDITS)[0]}
            show(reply["content"])
            break
        if quick and results[0][0] == "get_date":  # "Saturday, December 19, 2026"
            weekday, day, _ = results[0][1].split(", ")
            reply = {"role": "assistant", "content": f"It's {day if 'date' in text.lower() else weekday}."}
            show(reply["content"])
            break

        # ask again, now that the tool results are in messages
        reply = chat(messages, tools=tools, show=show)

    if reply.get("tool_calls"):  # hit the limit and still wanted more tools
        reply = {"role": "assistant", "content": "I got stuck on that one, so I stopped."}
        show(reply["content"])

    print()  # the words were already shown as they arrived
    speaking = False
    messages.append(reply)
