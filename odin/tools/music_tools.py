import subprocess  # lets Python run terminal commands
import time
from urllib.parse import quote  # makes text safe to put in a link (spaces become %20)

from screen import everything, read_app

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
        if action in ("play", "pause"):  # Spotify can miss these while a song loads, and repeating is safe
            run_applescript(f'tell application "Spotify" to {ACTIONS[action]}')
        state, track = now_playing()

    if state == wanted:
        return f"Spotify is now {state}: {track}."
    return f"Tried to {action}, but Spotify says it is {state or 'not responding'}."


# Spotify only shares what's on its screen if it STARTS with this setting
SHARE_SCREEN = "--force-renderer-accessibility"

# versions nobody means unless they say so
REMAKES = ("karaoke", "instrumental", "backing version", "vocal version", "tribute",
           "cover", "made popular by", "in the style of", "originally performed",
           "slowed", "sped up", "lofi", "lo-fi")

asked_to_restart = False  # so ODIN can't restart Spotify without really asking first


def wait_until(check, seconds):
    # keep checking until it's true, instead of guessing how long to sleep
    deadline = time.time() + seconds
    while time.time() < deadline:
        answer = check()
        if answer:
            return answer
        time.sleep(0.2)
    return None


def spotify_command():
    # how Spotify was started, or "" if it's closed
    pid = subprocess.run(["pgrep", "-x", "Spotify"], capture_output=True, text=True).stdout.strip()
    if not pid:
        return ""
    return subprocess.run(["ps", "-o", "args=", "-p", pid.split()[0]], capture_output=True, text=True).stdout


def open_spotify():
    """Open Spotify so ODIN can read its screen. If it's already open, just switch to it."""
    return subprocess.run(["open", "-a", "Spotify", "--args", SHARE_SCREEN], capture_output=True).returncode == 0


def restart_spotify():
    run_applescript('tell application "Spotify" to quit')
    if not wait_until(lambda: not spotify_command(), 15):
        return False
    return open_spotify()


def simplify(text):
    # "Don\u2019t Stop!" -> "dont stop", so small differences don't matter
    text = text.lower().replace("&", "and")
    return " ".join("".join(c for c in text if c.isalnum() or c.isspace()).split())


def read_results(search):
    """The songs on Spotify's search page, top result first."""
    page_name = simplify("Search for " + search.replace(" ", "+"))
    for item in everything(read_app("Spotify")):
        if item["role"] == "AXGroup" and simplify(item["name"]).startswith(page_name):
            songs = []
            for row in everything([item]):
                if row["role"] != "AXRow":
                    continue
                # each row holds one result: a link to the song and a link to each artist
                links = [x for x in everything([row]) if x["url"]]
                track = next((x for x in links if "/track/" in x["url"]), None)
                if track:
                    artists = [x["name"] for x in links if "/artist/" in x["url"]]
                    track_id = track["url"].split("/track/")[1].split("?")[0]
                    songs.append({"title": track["name"], "artists": artists, "id": track_id})
            return songs
    return []


def pick_song(songs, title, artist):
    """The best match, or None. Never settles for the wrong artist or a remake."""
    wanted, by = simplify(title), simplify(artist)

    def fits(song):
        name = simplify(song["title"])
        if any(simplify(w) in name and simplify(w) not in wanted for w in REMAKES):
            return False
        if by and not any(by in simplify(a) or simplify(a) in by for a in song["artists"] if simplify(a)):
            return False
        return wanted in name

    matches = [song for song in songs if fits(song)]
    exact = [song for song in matches if simplify(song["title"]) == wanted]
    return (exact or matches or [None])[0]


def play_song(title, artist="", restart_ok=False):
    global asked_to_restart
    search = f"{title} {artist}".strip()
    link = "spotify:search:" + quote(search, safe="")
    press_play = f"Spotify's search for {search} is open, but nothing new is playing and you can't start it. Tell Rori to press play on it in Spotify."

    # 1. make sure Spotify is open in a way ODIN can read
    command = spotify_command()
    if not command:
        if not open_spotify():
            return "Couldn't open Spotify. It may not be installed."
    elif SHARE_SCREEN not in command:
        playing = now_playing()[0] == "playing"
        if playing and not (restart_ok and asked_to_restart):
            asked_to_restart = True
            return ("Nothing new is playing yet. Spotify has to restart first, which stops the current song. "
                    "Ask Rori if that's okay. If yes, call play_song again with restart_ok true.")
        if not restart_spotify():
            return "Couldn't restart Spotify, so nothing new is playing."
    asked_to_restart = False
    if SHARE_SCREEN not in command:  # just opened, so let its first page load
        wait_until(lambda: any(x["role"] == "AXLink" for x in everything(read_app("Spotify"))), 30)

    # 2. search, and read the results until there's a match or the page stops changing
    subprocess.run(["open", link], capture_output=True)
    before = []

    def finished():
        nonlocal before
        songs = read_results(search)
        done = songs and (pick_song(songs, title, artist) or songs == before)
        before = songs
        return songs if done else None

    songs = wait_until(finished, 12)
    if not songs:
        return press_play

    # 3. pick the right one and play it by its ID
    song = pick_song(songs, title, artist)
    if not song:
        return f"Couldn't find a clear match for {search}. " + press_play
    uri = "spotify:track:" + song["id"]
    run_applescript(f'tell application "Spotify" to play track "{uri}"')

    # 4. check that it's really playing
    def started():
        state, track = now_playing()
        return track if state == "playing" and simplify(song["title"]) in simplify(track) else None

    track = wait_until(started, 6)
    return f"Spotify is now playing: {track}." if track else press_play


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
        "description": "Find a specific song in Spotify and play it. Always use this when Rori names a song, like 'play Passionfruit by Drake'.",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Only the song's name, e.g. Passionfruit"},
                "artist": {"type": "string", "description": "The artist, if Rori said one, e.g. Drake"},
                "restart_ok": {"type": "boolean", "description": "Only true after Rori says yes to restarting Spotify"},
            },
            "required": ["title"],
        },
    },
}
