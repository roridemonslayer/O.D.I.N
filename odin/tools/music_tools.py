import subprocess  # lets Python run terminal commands
import time
from urllib.parse import quote  # makes text safe to put in a link (spaces become %20)

# what the model can ask for -> what Spotify calls it
ACTIONS = {
    "play": "play",
    "pause": "pause",
    "skip": "next track",
    "previous": "previous track",
}


def run_applescript(script):
    # osascript is the Mac command that sends instructions to an app
    return subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=60)


def now_playing():
    # asks Spotify for its real state, e.g. ("playing", "Passionfruit by Drake")
    result = run_applescript(
        'tell application "Spotify" to return (player state as string) & linefeed'
        ' & (name of current track) & " by " & (artist of current track)'
    )
    state, _, track = result.stdout.strip().partition("\n")
    return state, track


def music(action):
    if action not in ACTIONS:
        return f"Can't do '{action}'. Choose from: {', '.join(ACTIONS)}."

    # talking to a closed app would open it, so check first
    running = run_applescript('application "Spotify" is running')
    if running.stdout.strip() != "true" and action != "play":
        return "Spotify isn't open, so nothing is playing."

    result = run_applescript(f'tell application "Spotify" to {ACTIONS[action]}')
    if result.returncode != 0:
        return f"Spotify didn't respond to {action}: {result.stderr.strip()}"

    # don't assume it worked: check, giving the song up to 3 seconds to load
    wanted = "paused" if action == "pause" else "playing"
    deadline = time.time() + 3
    state, track = now_playing()
    while state != wanted and time.time() < deadline:
        time.sleep(0.2)
        state, track = now_playing()

    if state == wanted:
        return f"Spotify is now {state}: {track}."
    return f"Tried to {action}, but Spotify says it is {state or 'not responding'}."


def play_song(song):
    # the search is part of the link, so Spotify opens with it already filled in
    result = subprocess.run(["open", "spotify:search:" + quote(song, safe="")], capture_output=True)
    if result.returncode == 0:
        return f"Opened Spotify's search for {song}. It is NOT playing, and you can't start it. Tell Rori to press play on it in Spotify."
    return "Couldn't open Spotify. It may not be installed."


MUSIC_TOOL = {
    "type": "function",
    "function": {
        "name": "music",
        "description": "Control music that is already loaded in Spotify: play (resume), pause, skip to the next song, or go to the previous song. Do not use this to find a specific song.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": list(ACTIONS), "description": "What to do"},
            },
            "required": ["action"],
        },
    },
}

PLAY_SONG_TOOL = {
    "type": "function",
    "function": {
        "name": "play_song",
        "description": "Find a specific song, artist, or album in Spotify. Use this when Rori names what to play, like 'play Passionfruit by Drake'.",
        "parameters": {
            "type": "object",
            "properties": {
                "song": {"type": "string", "description": "The song and the artist if given, e.g. Passionfruit Drake"},
            },
            "required": ["song"],
        },
    },
}
