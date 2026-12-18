import json
import random
import subprocess  # lets Python run terminal commands
import time
from difflib import SequenceMatcher  # scores how alike two pieces of text are
from pathlib import Path
from urllib.parse import quote  # makes text safe to put in a link (spaces become %20)

from screen import everything, press, read_app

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

    before = now_playing()[1]
    result = run_applescript(f'tell application "Spotify" to {ACTIONS[action]}')
    if result.returncode != 0:
        return f"Spotify didn't respond to {action}: {result.stderr.strip()}"

    # don't assume it worked: check, giving the song up to 3 seconds to load
    wanted = "paused" if action == "pause" else "playing"
    deadline = time.time() + 3
    changes_song = action in ("skip", "previous")
    state, track = now_playing()
    # after a skip, Spotify still shows the old song for a moment, so wait for a new one too
    while (state != wanted or (changes_song and track == before)) and time.time() < deadline:
        time.sleep(0.2)
        if action in ("play", "pause"):  # Spotify can miss these while a song loads, and repeating is safe
            run_applescript(f'tell application "Spotify" to {ACTIONS[action]}')
        state, track = now_playing()

    if state == wanted:
        return f"Spotify is now {state}: {track}."
    return f"Tried to {action}, but Spotify says it is {state or 'not responding'}."


# versions nobody means unless they say so
REMAKES = ("karaoke", "instrumental", "backing version", "vocal version", "tribute",
           "cover", "made popular by", "in the style of", "originally performed",
           "slowed", "sped up", "lofi", "lo-fi")

def wait_until(check, seconds):
    # keep checking until it's true, instead of guessing how long to sleep
    deadline = time.time() + seconds
    while time.time() < deadline:
        answer = check()
        if answer:
            return answer
        time.sleep(0.2)
    return None


def show_labels():
    """Ask Spotify to share the names of what's on its screen, like a screen reader would."""
    # this works while Spotify is running, so it never has to restart
    run_applescript(
        'tell application "System Events" to tell process "Spotify"'
        ' to set value of attribute "AXEnhancedUserInterface" to true'
    )
    return any(item["role"] == "AXLink" for item in read_spotify())


def simplify(text):
    # "Don\u2019t Stop!" -> "dont stop", so small differences don't matter
    text = text.lower().replace("&", "and")
    return " ".join("".join(c for c in text if c.isalnum() or c.isspace()).split())


def read_spotify():
    """Everything on Spotify's screen, as one flat list."""
    windows = read_app("Spotify")
    if not windows:  # a full-screen Spotify can't be read once you switch away, so switch back
        subprocess.run(["open", "-a", "Spotify"], capture_output=True)
    return list(everything(windows))


def read_results(search):
    """The songs on Spotify's search page, top result first."""
    page_name = simplify("Search for " + search.replace(" ", "+"))
    for item in read_spotify():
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
        # close enough counts too, so a typo like "hoottie" still finds "hootie"
        return wanted in name or SequenceMatcher(None, wanted, name).ratio() > 0.8

    matches = [song for song in songs if fits(song)]
    exact = [song for song in matches if simplify(song["title"]) == wanted]
    return (exact or matches or [None])[0]


def play_song(title, artist=""):
    search = f"{title} {artist}".strip()
    link = "spotify:search:" + quote(search, safe="")
    press_play = f"Spotify's search for {search} is open, but nothing new is playing and you can't start it. Tell Rori to press play on it in Spotify."

    # 1. open Spotify (or switch to it) and get it to share what's on its screen
    if subprocess.run(["open", "-a", "Spotify"], capture_output=True).returncode != 0:
        return "Couldn't open Spotify. It may not be installed."
    if not wait_until(show_labels, 30):
        subprocess.run(["open", link], capture_output=True)
        return press_play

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


def find_artist(artist):
    """The artist's Spotify ID from the search page, or None."""
    page_name = simplify("Search for " + artist.replace(" ", "+"))
    for item in read_spotify():
        if item["role"] == "AXGroup" and simplify(item["name"]).startswith(page_name):
            for link in everything([item]):
                alike = SequenceMatcher(None, simplify(link["name"]), simplify(artist)).ratio()
                if "/artist/" in link["url"] and alike > 0.8:
                    return link["url"].split("/artist/")[1].split("/")[0].split("?")[0]
    return None


def song_buttons(items):
    # every song in a list has a button named like "Play Digital Bath by Deftones"
    # skip the library sidebar, or "Play Call Me by Your Name" looks like a song too
    tables = [x for x in items if x["role"] == "AXTable" and x["name"] != "Your Library"]
    rows = [x for x in everything(tables) if x["role"] == "AXRow"]
    buttons = [x for row in rows for x in everything([row]) if x["role"] == "AXButton"]
    return [b for b in buttons if b["name"].startswith("Play ") and " by " in b["name"]]


# artists ODIN has looked up before, so it only has to search for each one once
SAVED_ARTISTS = Path(__file__).with_name("artist_ids.json")


def load_artists():
    try:
        return json.loads(SAVED_ARTISTS.read_text())
    except (OSError, ValueError):  # no file yet, or it got damaged
        return {}


def get_artist_id(artist):
    """The artist's Spotify ID: from the saved list if possible, otherwise by searching."""
    saved = load_artists()
    name = simplify(artist)
    if name not in saved:
        if not wait_until(show_labels, 15):
            return None
        subprocess.run(["open", "spotify:search:" + quote(artist, safe="")], capture_output=True)
        found = wait_until(lambda: find_artist(artist), 8)
        if not found:
            return None
        saved[name] = found
        SAVED_ARTISTS.write_text(json.dumps(saved, indent=2))
    return saved[name]


def play_artist(artist, liked_only=False):
    if not now_playing()[0]:  # Spotify is closed, so open it and wait until it answers
        if subprocess.run(["open", "-a", "Spotify"], capture_output=True).returncode != 0:
            return "Couldn't open Spotify. It may not be installed."
        wait_until(lambda: now_playing()[0], 15)

    artist_id = get_artist_id(artist)
    if not artist_id:
        return f"Couldn't find {artist} on Spotify's screen. Nothing new is playing. Tell Rori to keep Spotify in front and ask again."
    if liked_only:
        return play_liked(artist, artist_id)

    # play the artist straight from their ID: no page to open, nothing to click
    before = now_playing()[1]
    run_applescript(f'tell application "Spotify" to play track "spotify:artist:{artist_id}"')

    def started():
        state, track = now_playing()
        new = track != before or simplify(artist) in simplify(track)
        return track if state == "playing" and new else None

    track = wait_until(started, 6)
    if not track:
        return f"Spotify didn't start playing {artist}."

    # Spotify always starts an artist on the same song, and its shuffle uses the same
    # order each time. So jump ahead a random number of songs to mix it up.
    run_applescript('tell application "Spotify" to set shuffling to true')
    for _ in range(random.randint(1, 5)):
        run_applescript('tell application "Spotify" to next track')
    track = settled_track() or track

    # if this artist is only featured on it, try a few more for one of their own
    for _ in range(3):
        if simplify(artist) in simplify(track.rsplit(" by ", 1)[-1]):
            break
        music("skip")
        track = now_playing()[1]
    return f"Spotify is now playing: {track}."


def settled_track():
    """The song that's playing, once it stops changing."""
    last = None

    def same_twice():
        nonlocal last
        state, track = now_playing()
        done = state == "playing" and track == last
        last = track
        return track if done else None

    return wait_until(same_twice, 5)


def play_liked(artist, artist_id):
    """Play a random song from the ones by this artist that Rori has liked."""
    subprocess.run(["open", "-a", "Spotify"], capture_output=True)
    if not wait_until(show_labels, 15):
        return f"Couldn't see Spotify's screen, so ODIN doesn't know if {artist} is there. Nothing new is playing. Tell Rori to keep Spotify in front and ask again."

    # 1. open the artist's page, and wait until it stops changing
    subprocess.run(["open", "spotify:artist:" + artist_id], capture_output=True)
    ending = f"/artist/{artist_id}/saved"
    before = 0

    def artist_page():
        nonlocal before
        items = read_spotify()
        here = any(x["name"].startswith("Listen to ") for x in items) and any(x["name"] == "Popular" for x in items)
        if here and any(x["url"].endswith(ending) for x in items):
            return items  # found the liked link, no need to wait for the rest
        done = here and song_buttons(items) and len(items) == before
        before = len(items)
        return items if done else None

    page = wait_until(artist_page, 12)
    if not page:
        return f"Couldn't read {artist}'s page, so nothing new is playing."
    liked = next((x for x in page if x["url"].endswith(ending)), None)
    if not liked:
        return f"Rori has no liked songs by {artist}. Nothing new is playing. Offer to play one of their popular songs instead."

    # 2. click through to the list of liked songs
    press("Spotify", liked)

    def liked_page():
        items = read_spotify()
        here = any(x["name"].startswith("Liked Songs by ") for x in items)
        return song_buttons(items) if here else None

    # 3. press play on a random one. Spotify keeps going through the same list after it
    for attempt in range(3):  # the page can shift while loading, so look again if a press misses
        buttons = wait_until(liked_page, 10)
        if not buttons:
            return f"Couldn't open Rori's liked songs by {artist}, so nothing new is playing."
        button = random.choice(buttons)
        if press("Spotify", button):
            break
    else:
        return "Couldn't press play, so nothing new is playing."

    title = simplify(button["name"].removeprefix("Play ").rsplit(" by ", 1)[0])

    def started():
        state, track = now_playing()
        return track if state == "playing" and title in simplify(track) else None

    track = wait_until(started, 6)
    if not track:
        return "Pressed play, but Spotify didn't start the song."
    return f"Spotify is now playing: {track}, from Rori's liked songs."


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
        "description": "Find a specific song in Spotify and play it. Use this only when Rori names a song, like 'play Passionfruit by Drake'. If Rori only names an artist, use play_artist instead.",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Only the song's name, e.g. Passionfruit"},
                "artist": {"type": "string", "description": "The artist, if Rori said one, e.g. Drake"},
            },
            "required": ["title"],
        },
    },
}

PLAY_ARTIST_TOOL = {
    "type": "function",
    "function": {
        "name": "play_artist",
        "description": "Play music by an artist when Rori names an artist but no song, like 'play some Deftones' or 'play Deftones from my liked songs'.",
        "parameters": {
            "type": "object",
            "properties": {
                "artist": {"type": "string", "description": "The artist's name, e.g. Deftones"},
                "liked_only": {"type": "boolean", "description": "Only include this, as true, if Rori asks for their liked or saved songs. Otherwise leave it out."},
            },
            "required": ["artist"],
        },
    },
}
