import random
import re
import subprocess  # lets Python run terminal commands
import time
import unicodedata
from difflib import SequenceMatcher  # scores how alike two pieces of text are
from functools import wraps

from screen import allowed, everything, press, row_count, read_app, select, type_into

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


def playing_artist():
    """Only the artist of the current song, or "" if there isn't one."""
    if run_applescript('application "Spotify" is running').stdout.strip() != "true":
        return ""
    return run_applescript('tell application "Spotify" to return artist of current track').stdout.strip()


def music(action):
    if action not in ACTIONS:
        return f"Can't do '{action}'. Choose from: {', '.join(ACTIONS)}."

    # talking to a closed app would open it, so check first
    just_opened = False
    running = run_applescript('application "Spotify" is running')
    if running.stdout.strip() != "true":
        if action != "play":
            return "Spotify isn't open, so nothing is playing."
        # pressing play doesn't need Spotify's window, so only wait until it answers
        was_in = app_in_front()
        answering = open_in_background() and wait_until(lambda: now_playing()[0], 45)
        go_back_to(was_in)
        if not answering:
            return "Spotify is taking too long to open, so nothing is playing yet."
        just_opened = True

    before = now_playing()[1]
    result = run_applescript(f'tell application "Spotify" to {ACTIONS[action]}')
    if result.returncode != 0:
        return f"Spotify didn't respond to {action}: {result.stderr.strip()}"

    # don't assume it worked: check, giving the song a few seconds to load
    wanted = "paused" if action == "pause" else "playing"
    deadline = time.time() + (15 if just_opened else 3)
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


def whats_playing():
    # songs change on their own, so always ask Spotify instead of remembering
    if run_applescript('application "Spotify" is running').stdout.strip() != "true":
        return "Spotify isn't open, so nothing is playing."
    state, track = now_playing()
    return f"Spotify is now {state}: {track}." if state in ("playing", "paused") else "Nothing is playing."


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
    return any(item["role"] == "AXLink" for item in read_part("page"))


def simplify(text):
    # "Don\u2019t Stop!" -> "dont stop", so small differences don't matter
    text = text.lower().replace("&", "and")
    return " ".join("".join(c for c in text if c.isalnum() or c.isspace()).split())


def read_spotify():
    """Everything on Spotify's screen, as one flat list. Works while it's hidden, but it's slow:
    the window has thousands of things in it. Use read_part when only one part is needed."""
    return list(everything(read_app("Spotify")))


PARTS = {}  # where each part of the window is, so it only has to be found once


def is_part(item, name):
    if name == "page":  # the middle of the window. Its name changes, like "Search for ivy | Spotify"
        return item["role"] == "AXGroup" and item["name"].endswith("| Spotify")
    return item["role"] in ("AXGroup", "AXTable") and item["name"] == name


def read_part(name):
    """Only one part of Spotify's window: "page" (the middle), "Now playing bar" or "Your Library".
    Reading a part takes about a third of a second, and the whole window over a second."""
    if name in PARTS:
        part = read_app("Spotify", start=PARTS[name])
        if part and is_part(part[0], name):
            return list(everything(part))
    # first time, or the layout changed: read everything once to find it again
    items = read_spotify()
    found = next((x for x in items if is_part(x, name)), None)
    if not found:
        return items
    PARTS[name] = found["path"]
    return list(everything([found]))


def spotify_ready():
    """Make sure Spotify is open and readable, without bringing it to the front."""
    if not allowed():  # waiting won't help, and it isn't Spotify's fault
        raise PermissionError("macOS isn't letting ODIN read Spotify. Turn on the app ODIN is running in, under "
                              "System Settings, Privacy and Security, Accessibility. Then restart ODIN.")
    if any(item["role"] == "AXLink" for item in read_part("page")):
        return True
    was_in = app_in_front()
    # if it's already running, "open" makes Spotify jump forward even with -g,
    # so only use it when there's no window to read
    if not read_app("Spotify") and not open_in_background():
        return False

    def ready():
        # Spotify can jump forward by itself while it starts, so send Rori straight back
        go_back_to(was_in)
        return show_labels()

    is_ready = bool(wait_until(ready, 30))
    go_back_to(was_in)
    return is_ready


def open_in_background():
    # -g means "don't bring it forward". The last part makes Spotify share what's in its window
    # from the start, because it doesn't when it's opened in the background.
    # It only counts if Spotify was closed.
    return subprocess.run(["open", "-g", "-a", "Spotify", "--args", "--force-renderer-accessibility"],
                          capture_output=True).returncode == 0


CANT_READ = "Spotify is open, but I can't read its window, so nothing new is playing. Quitting Spotify and asking again should fix it."


def search_page(search):
    """What's on the search page, once it's showing this search and not an older one."""
    wanted = simplify("Search for " + search).replace(" ", "")
    for item in read_part("page"):
        page = simplify(item["name"].replace("| Spotify", "").replace("+", " ")).replace(" ", "")
        if item["role"] == "AXGroup" and page == wanted:
            return list(everything([item]))
    return []


def app_in_front():
    return run_applescript('tell application "System Events" to return name of first process whose frontmost is true').stdout.strip()


def go_back_to(was_in):
    """If Spotify came forward, return Rori to the app they were in."""
    if was_in and was_in != "Spotify" and app_in_front() == "Spotify":
        run_applescript(f'tell application "System Events" to set frontmost of process "{was_in}" to true')


def put_back(function):
    """Nothing here brings Spotify forward on purpose, but if it happens, undo it."""
    @wraps(function)
    def wrapped(*args, **kwargs):
        was_in = app_in_front()
        try:
            return function(*args, **kwargs)
        finally:
            go_back_to(was_in)
    return wrapped


search_box = None  # remembered, because finding it means reading the whole window


def find_search_box():
    global search_box
    # selecting it also checks it's still there and still the search box
    if not (search_box and select("Spotify", search_box)):
        search_box = next((x for x in read_spotify() if x["name"] == "What do you want to play?"), None)
    return search_box


def wait_for_page(check, seconds):
    """Like wait_until, but keeps nudging Spotify, which updates slowly while it's hidden."""
    search_box = find_search_box()

    def nudge_and_check():
        if search_box:
            select("Spotify", search_box)
        return check()

    return wait_until(nudge_and_check, seconds)


TOO_SLOW = "Spotify is responding too slowly right now, so the search didn't finish. It may well be on Spotify. Ask again in a moment."


def row_names(page):
    return [x["name"] for x in page if x["role"] == "AXRow"]


def search_spotify(search, find):
    """Type into Spotify's search box, then return whatever find() spots in the results.
    None means it's really not there. If Spotify was too slow to tell, this raises an error instead."""
    # when the Mac is busy, the last search's results can stay up for 7+ seconds under the new search's name
    page = read_part("page")
    old = row_names(page) if page and page[0]["name"].startswith("Search for") and not search_page(search) else None
    for attempt in range(3):
        search_box = wait_until(find_search_box, 5)
        typed = search_box and type_into("Spotify", search_box, search)
        if typed and wait_for_page(lambda: search_page(search), 4):
            break
        # it isn't reacting, so ask for its labels again and retry. Never bring it forward:
        # Rori would rather hear "couldn't find it" than have Spotify pop up
        show_labels()
    else:
        raise TimeoutError(TOO_SLOW)

    before, since = None, time.time()

    def results():
        nonlocal before, since
        page = search_page(search)
        found = find(page)
        if found:
            return found
        # the new page shows old results for a moment, so only give up
        # once it has stayed the same for a while
        names = row_names(page)
        if names == old:
            return None  # these are from the last search
        if names != before:
            before, since = names, time.time()
        return "nothing" if names and time.time() - since > 2.5 else None

    answer = wait_for_page(results, 15)
    if not answer:
        raise TimeoutError(TOO_SLOW)
    return None if answer == "nothing" else answer


def read_rows(items):
    """Every row in a list: its links and its play button."""
    # skip the library sidebar, or "Play Call Me by Your Name" looks like a song too
    tables = [x for x in items if x["role"] == "AXTable" and x["name"] != "Your Library"]
    rows = []
    for row in everything(tables):
        if row["role"] == "AXRow":
            inside = list(everything([row]))
            rows.append({
                "links": [x for x in inside if x["url"]],
                "button": next((x for x in inside if x["role"] == "AXButton"
                                and (x["name"] + " ").startswith(("Play ", "Pause "))), None),
            })
    return rows


def pick_song(songs, title, artist):
    """The best match, or None. Never settles for the wrong artist or a remake."""
    wanted, by = simplify(title), simplify(artist)

    def fits(song):
        name = simplify(song["title"])
        if any(simplify(w) in name and simplify(w) not in wanted for w in REMAKES):
            return False
        # typos are fine here too, so "beabadobee" still finds "beabadoobee"
        if by and not any(by in a or a in by or SequenceMatcher(None, by, a).ratio() > 0.8
                          for a in map(simplify, song["artists"]) if a):
            return False
        # close enough counts too, so a typo like "hoottie" still finds "hootie"
        return wanted in name or SequenceMatcher(None, wanted, name).ratio() > 0.8

    matches = [song for song in songs if fits(song)]
    exact = [song for song in matches if simplify(song["title"]) == wanted]
    return (exact or matches or [None])[0]


def wait_for_song(right_one):
    """Wait until Spotify is really playing a song that passes the check."""
    def check():
        state, track = now_playing()
        return track if state == "playing" and right_one(track) else None

    return wait_until(check, 6)


def song_in(row):
    """The song in a row of results, or None."""
    track = next((x for x in row["links"] if "/track/" in x["url"]), None)
    if not track or not row["button"]:
        return None
    artists = [x["name"] for x in row["links"] if "/artist/" in x["url"]]
    return {"title": track["name"], "artists": artists, "button": row["button"]}


def artist_in(row, artist):
    """The artist in a row of results, if it's the one Rori asked for."""
    link = row["links"][0] if row["links"] else None
    if not link or not row["button"] or "/artist/" not in link["url"]:
        return None
    if SequenceMatcher(None, simplify(link["name"]), simplify(artist)).ratio() <= 0.8:
        return None
    return {"name": link["name"], "link": link, "button": row["button"]}


@put_back
def play_song(title, artist=""):
    if not spotify_ready():
        return CANT_READ

    def find(page):
        songs = [song for song in map(song_in, read_rows(page)) if song]
        return pick_song(songs, title, artist)

    search = f"{title} {artist}".strip()
    song = search_spotify(search, find)
    if not song:
        return f"Couldn't find {search} on Spotify. Nothing new is playing."
    return start_song(song)


def start_song(song):
    # a button that says Pause means it's already playing
    if not song["button"]["name"].startswith("Pause") and not press("Spotify", song["button"]):
        return "Couldn't press play, so nothing new is playing."
    track = wait_for_song(lambda track: simplify(song["title"]) in simplify(track))
    return f"Spotify is now playing: {track}." if track else "Pressed play, but Spotify didn't start the song."


def like_button():
    """The song in Spotify's bottom bar, and its like button."""
    items = read_part("Now playing bar")
    if not items or items[0]["name"] != "Now playing bar":
        items = []
    title = next((x["name"] for x in items if x["role"] == "AXLink"), "")
    button = next((x for x in items if x["role"] == "AXButton"
                   and x["name"] in ("Add to Liked Songs", "Add to playlist")), None)
    return title, button


def current_song_button(doing):
    """The song that's playing and its like button, once Spotify's bar is showing that song.
    Returns (song, button), or (None, a sentence saying why not)."""
    state, track = now_playing() if run_applescript('application "Spotify" is running').stdout.strip() == "true" else ("", "")
    if state not in ("playing", "paused") or not track:
        return None, f"Nothing is playing, so there's no song to {doing}."
    if not spotify_ready():
        return None, "I couldn't read Spotify, so I didn't change anything."

    def right_song():
        # a hidden Spotify can still show an older song, so wait until the bar matches what's really playing
        title, button = like_button()
        return button if button and title and track.startswith(title + " by ") else None

    button = wait_for_page(right_song, 15)  # usually quick, but slow when the Mac is busy
    if not button or now_playing()[1] != track:
        return None, f"Spotify wasn't showing {track} yet, so I didn't change anything."
    return track, button


def bar_button_says(track, name):
    title, button = like_button()
    return bool(button) and track.startswith(title + " by ") and button["name"] == name


@put_back
def like_current_song():
    """Add the song that's playing to Rori's liked songs."""
    track, button = current_song_button("like")
    if not track:
        return button
    # this button opens a playlist menu once a song is liked, so don't press it then
    if button["name"] == "Add to playlist":
        return f"{track} is already in Rori's liked songs."
    if not press("Spotify", button):
        return f"I couldn't press the like button, so I didn't add {track}."

    if wait_for_page(lambda: bar_button_says(track, "Add to playlist"), 10):
        return f"Added {track} to Rori's liked songs."
    return f"I pressed like on {track}, but I can't tell if it worked. Check Spotify."


def menu_item(names, role=None):
    return next((x for x in read_spotify() if x["name"] in names and (not role or x["role"] == role)), None)


@put_back
def unlike_current_song():
    """Take the song that's playing out of Rori's liked songs, through the "Saved in" menu."""
    track, button = current_song_button("remove")
    if not track:
        return button
    if button["name"] == "Add to Liked Songs":
        return f"{track} isn't in Rori's liked songs."
    # once a song is liked, this button opens a menu where Liked Songs can be unticked
    if not press("Spotify", button):
        return f"I couldn't open Spotify's menu, so {track} is still in Rori's liked songs."
    liked = wait_for_page(lambda: menu_item(["Liked Songs"], "AXMenuItem"), 5)
    done = liked and press("Spotify", liked) and wait_for_page(lambda: menu_item(["Done"], "AXButton"), 5)
    if done and press("Spotify", done):
        if wait_for_page(lambda: bar_button_says(track, "Add to Liked Songs"), 10):
            return f"Removed {track} from Rori's liked songs."
        return f"I pressed remove on {track}, but I can't tell if it worked. Check Spotify."
    # something didn't go as expected, so close the menu without saving anything
    cancel = menu_item(["Cancel"], "AXButton")
    if cancel:
        press("Spotify", cancel)
    return f"I couldn't remove {track}, so it's still in Rori's liked songs."


@put_back
def play_liked_songs():
    """Shuffle all of Rori's liked songs, using the Liked Songs button in Spotify's sidebar."""
    if not spotify_ready():
        return CANT_READ

    def find_button():
        # only look in the sidebar: lots of strangers' playlists are called "liked songs" too
        library = read_part("Your Library")
        if not library or library[0]["name"] != "Your Library":
            return None
        return next((x for x in library if x["role"] == "AXButton"
                     and x["name"] in ("Play Liked Songs", "Pause Liked Songs")), None)

    button = wait_for_page(find_button, 20)  # the sidebar loads last when Spotify just opened
    if not button:
        return "Couldn't find Liked Songs in Spotify's sidebar, so nothing new is playing."
    run_applescript('tell application "Spotify" to set shuffling to true')
    # a button that says Pause means the list is already playing
    if button["name"].startswith("Play"):
        if not press("Spotify", button):
            return "Couldn't press play, so nothing new is playing."
        # the button flips to Pause once the list is really playing
        if not wait_for_page(lambda: (find_button() or {"name": ""})["name"].startswith("Pause"), 6):
            return "Pressed play, but Spotify didn't start the liked songs."
    run_applescript('tell application "Spotify" to next track')  # or it picks up at the last song played
    track = settled_track()
    return f"Spotify is now playing: {track}, from Rori's liked songs." if track else "Spotify didn't start the liked songs."


@put_back
def play_artist(artist, liked_only=False, rank=None):
    # "play their most popular song" means whoever is playing now
    if simplify(artist) in ("them", "they", "their", "him", "his", "her", "this artist", "that artist", "same artist", "the same artist", "current artist"):
        artist = playing_artist()
        if not artist:
            return "Nothing is playing, so it's not clear which artist Rori means. Ask who."
    # the model sometimes thinks "some music" or "liked songs" is an artist
    if simplify(artist) in ("", "music", "some music", "any music", "songs", "some songs", "something", "anything", "muisc"):
        return music("play")
    if simplify(artist) in ("liked songs", "my liked songs", "liked song", "liked", "likes", "my likes", "saved songs"):
        return play_liked_songs()
    if not spotify_ready():
        return CANT_READ

    def find(page):
        return next(filter(None, (artist_in(row, artist) for row in read_rows(page))), None)

    found = search_spotify(artist, find)
    if not found:
        return f"Couldn't find an artist called {artist} on Spotify. Nothing new is playing."
    if rank:
        return play_ranked(found, int(rank))
    return play_liked(found) if liked_only else start_artist(found)


def popular_buttons(name):
    """The play buttons in the artist's Popular list, in order, or None while it loads."""
    items = read_part("page")
    # the page's name is "Listen to SZA Songs | Spotify", so an older artist's page doesn't count
    if not items or not items[0]["name"].startswith("Listen to " + name):
        return None
    buttons = {}
    for row in everything([x for x in items if x["role"] == "AXTable"][:1]):
        number = row["name"].split(" ", 1)[0]
        if row["role"] == "AXRow" and number.isdigit():
            buttons[int(number)] = next((x for x in everything([row]) if x["role"] == "AXButton"
                                         and x["name"].startswith(("Play ", "Pause "))), None)
    return buttons or None


def play_ranked(artist, rank):
    """Play the artist's 1st to 10th most popular song, from their page's Popular list."""
    name = artist["name"]
    if not 1 <= rank <= 10:
        return f"Spotify only shows {name}'s top 10 songs, so pick a number from 1 to 10. Nothing new is playing."
    press("Spotify", artist["link"])
    buttons = wait_for_page(lambda: popular_buttons(name), 12)
    if buttons and rank not in buttons:
        # only 5 show until "See more" is pressed
        more = next((x for x in read_part("page") if x["role"] == "AXButton" and x["name"] == "See more"), None)
        if more and press("Spotify", more):
            buttons = wait_for_page(lambda: (popular_buttons(name) or {}).get(rank) and popular_buttons(name), 8) or buttons
    button = (buttons or {}).get(rank)
    if not button:
        return f"Couldn't read {name}'s popular songs, so nothing new is playing."
    title = simplify(button["name"].split(" ", 1)[1].rsplit(" by ", 1)[0])
    if button["name"].startswith("Play") and not press("Spotify", button):
        return "Couldn't press play, so nothing new is playing."
    track = wait_for_song(lambda track: title in simplify(track))
    if not track:
        return "Pressed play, but Spotify didn't start the song."
    return f"Spotify is now playing: {track}, {name}'s number {rank} most popular song."


@put_back
def play_anything(name):
    """For "play deftones" or "play hello", where it could be an artist or a song."""
    if not spotify_ready():
        return CANT_READ

    def find(page):
        # whichever one Spotify ranks higher is most likely what Rori meant
        for row in read_rows(page):
            artist, song = artist_in(row, name), song_in(row)
            if artist:
                return start_artist, artist
            if song and pick_song([song], name, ""):
                return start_song, song
        return None

    found = search_spotify(name, find)
    if not found:
        return f"Couldn't find {name} on Spotify. Nothing new is playing."
    start, match = found
    return start(match)


def start_artist(found):
    before = now_playing()[1]
    if found["button"]["name"].startswith("Play"):
        if not press("Spotify", found["button"]):
            return "Couldn't press play, so nothing new is playing."
        own = simplify(found["name"])
        if not wait_for_song(lambda track: track != before or own in simplify(track)):
            return f"Spotify didn't start playing {found['name']}."

    # Spotify always starts an artist on the same song, and its shuffle uses the same
    # order each time. So jump ahead a random number of songs to mix it up.
    run_applescript('tell application "Spotify" to set shuffling to true')
    for _ in range(random.randint(1, 5)):
        run_applescript('tell application "Spotify" to next track')
    track = settled_track() or now_playing()[1]

    # if this artist is only featured on it, try a few more for one of their own
    for _ in range(3):
        if simplify(found["name"]) in simplify(track.rsplit(" by ", 1)[-1]):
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


def open_liked(artist):
    """Open the list of this artist's songs that Rori has liked.
    Returns a function that reads its play buttons, or a sentence saying why not."""
    name = artist["name"]
    ending = artist["link"]["url"].split(".com")[-1].split("?")[0] + "/saved"

    # 1. open the artist's page, and wait until it stops changing
    press("Spotify", artist["link"])
    before, since = 0, time.time()

    def artist_page():
        nonlocal before, since
        items = read_part("page")
        liked = next((x for x in items if x["url"].endswith(ending)), None)
        if liked:
            return liked
        here = any(x["name"].startswith("Listen to " + name) for x in items) and any(x["name"] == "Popular" for x in items)
        if not here or len(items) != before:
            before, since = len(items), time.time()
        return "none" if here and time.time() - since > 1.5 else None

    liked = wait_for_page(artist_page, 12)
    if not liked:
        return f"Couldn't read {name}'s page."
    if liked == "none":
        return f"Rori has no liked songs by {name}."

    # 2. click through to the list of liked songs
    press("Spotify", liked)

    def liked_page():
        items = read_part("page")
        # the list used to be called "Liked Songs by Frank Ocean", now it's a table named just "Frank Ocean"
        tables = [x for x in items if x["role"] == "AXTable" and x["name"] in (name, "Liked Songs by " + name)]
        if not tables:
            return None
        return [row["button"] for row in read_rows(list(everything(tables))) if row["button"] and " by " in row["button"]["name"]]

    return liked_page


@put_back
def liked_songs_by(artist):
    """List the songs by an artist that Rori has liked, without playing anything."""
    if not spotify_ready():
        return CANT_READ

    def find(page):
        return next(filter(None, (artist_in(row, artist) for row in read_rows(page))), None)

    found = search_spotify(artist, find)
    if not found:
        return f"Couldn't find an artist called {artist} on Spotify."
    liked_page = open_liked(found)
    if isinstance(liked_page, str):
        return liked_page
    buttons = wait_for_page(liked_page, 10) or []
    titles = list(dict.fromkeys(b["name"].split(" ", 1)[1].rsplit(" by ", 1)[0] for b in buttons))
    if not titles:
        return f"Spotify didn't show Rori's liked songs by {found['name']} in time. Ask again in a moment."
    # Spotify only loads the first rows of a long list while it's hidden (scrolling it does nothing), so say when some are missing
    table = next((x for x in read_part("page") if x["role"] == "AXTable" and x["name"] in (found["name"], "Liked Songs by " + found["name"])), None)
    total = row_count("Spotify", table) - 1 if table else 0  # the header counts as a row
    if total > len(buttons):
        return f"Rori has {total} liked songs by {found['name']}, but Spotify only shows me the first {len(buttons)} while it's in the background: {'; '.join(titles)}."
    return f"Rori has {len(titles)} liked songs by {found['name']}: {'; '.join(titles)}."


def play_liked(artist):
    """Play a random song from the ones by this artist that Rori has liked."""
    name = artist["name"]
    liked_page = open_liked(artist)
    if isinstance(liked_page, str):
        if liked_page.startswith("Rori has no"):
            return liked_page + " Nothing new is playing. Offer to play one of their popular songs instead."
        return liked_page.rstrip(".") + ", so nothing new is playing."

    # 3. press play on a random one. Spotify keeps going through the same list after it
    for attempt in range(3):  # the page can shift while loading, so look again if a press misses
        buttons = [b for b in wait_for_page(liked_page, 10) or [] if b["name"].startswith("Play")]
        if not buttons:
            return f"Couldn't open Rori's liked songs by {name}, so nothing new is playing."
        button = random.choice(buttons)
        if press("Spotify", button):
            break
    else:
        return "Couldn't press play, so nothing new is playing."

    title = simplify(button["name"].removeprefix("Play ").rsplit(" by ", 1)[0])
    track = wait_for_song(lambda track: title in simplify(track))
    if not track:
        return "Pressed play, but Spotify didn't start the song."
    return f"Spotify is now playing: {track}, from Rori's liked songs."



def best_name(names, wanted):
    """The name closest to what Rori said, or None if nothing is close."""
    want = simplify(wanted).removesuffix(" playlist").strip()
    scored = [(1.0 if simplify(n) == want else 0.9 if want and want in simplify(n) else
               SequenceMatcher(None, want, simplify(n)).ratio(), n) for n in names]
    score, name = max(scored, default=(0, None))
    return name if score > 0.75 else None


def library_playlist(name):
    """The play button of one of Rori's own playlists in the sidebar, or None."""
    library = read_part("Your Library")
    if not library or library[0]["name"] != "Your Library":
        return None
    # each playlist has a button like "Intimacy Playlist • Rori"
    names = {x["name"].split(" Playlist • ")[0].removesuffix(" Pinned").removesuffix(" Downloaded"): x
             for x in library if x["role"] == "AXButton" and " Playlist • " in x["name"]}
    found = best_name(names, name)
    if not found:
        return None
    return next((x for x in library if x["role"] == "AXButton"
                 and x["name"].strip() in ("Play " + found, "Pause " + found)), None)


@put_back
def play_playlist(name, everywhere=False):
    """Play a playlist: Rori's own first, then all of Spotify, unless Rori asked for a public one."""
    global last_opened
    if simplify(name).removeprefix("my ") in ("liked songs", "liked", "likes", "saved songs"):
        return play_liked_songs()
    if not spotify_ready():
        return CANT_READ
    button = None if everywhere else wait_for_page(lambda: library_playlist(name), 8)
    where = "Rori's playlist"
    if not button:
        def find(page):
            links = {x["name"]: x for x in page if "/playlist/" in x["url"]}
            found = best_name(links, name)
            return found and next((x for x in page if x["role"] == "AXButton"
                                   and x["name"].strip() in ("Play " + found, "Pause " + found)), None)
        button = search_spotify(name, find)
        where = "the Spotify playlist"
    if not button:
        return f"Couldn't find a playlist called {name}. Nothing new is playing."
    # "Party🎉" would be read out loud, so keep only words
    title = "".join(c for c in button["name"].split(" ", 1)[1] if c.isalnum() or c in " '’.&-,!?").strip()
    if where == "Rori's playlist":
        last_opened = button["name"].split(" ", 1)[1]
    if button["name"].startswith("Play"):
        before = now_playing()[1]
        if not press("Spotify", button):
            return "Couldn't press play, so nothing new is playing."
        wait_until(lambda: now_playing()[0] == "playing" and now_playing()[1] != before, 6)
    track = settled_track() or now_playing()[1]
    return f"Spotify is now playing: {track}, from {where} {title}."



@put_back
def is_liked():
    """Whether the song that's playing is in Rori's liked songs."""
    track, button = current_song_button("check")
    if not track:
        return button
    if button["name"] == "Add to playlist":
        return f"Yes, {track} is already in Rori's liked songs."
    return f"No, {track} isn't in Rori's liked songs yet."


def current_song_id():
    return run_applescript('tell application "Spotify" to return id of current track').stdout.strip().split(":")[-1]


def match_playlist(names, wanted):
    """The playlist Rori means, or None. Stricter than best_name, because a wrong match puts a song in the wrong place."""
    want = simplify(wanted)
    plain = {simplify(name): name for name in reversed(names) if simplify(name)}
    if want in plain:
        return plain[want]
    # "gym" finds "Gym days", but "rap" doesn't find "Therapy"
    whole_words = [name for key, name in plain.items() if f" {want} " in f" {key} "]
    if len(whole_words) == 1:
        return whole_words[0]
    # typos: "gmy" finds "gym". Numbers have to match, so "mix 2" never becomes "mix 1"
    def digits(text):
        return [c for c in text if c.isdigit()]
    def alike(key):
        return 1 if sorted(key) == sorted(want) else SequenceMatcher(None, want, key).ratio()
    close = [key for key in plain if digits(key) == digits(want) and alike(key) > 0.8]
    return plain[max(close, key=alike)] if close else None


def spoken(name):
    """A playlist's name without emojis, because ODIN's replies will be read out loud."""
    return "".join(c for c in name if c.isalnum() or c in " '\u2019.&-,!?#/").strip() or "that playlist"


def page_title():
    """The name of the playlist that's open, or "" if it's some other page."""
    page = next((x["name"] for x in read_part("page") if is_part(x, "page")), "")
    return page.rsplit(" - playlist by ", 1)[0] if " - playlist by " in page else ""


def open_details(playlist):
    """Open "Edit details" on the playlist that's open. Returns the box its name goes in, or None."""
    edit = wait_for_page(lambda: next((x for x in read_part("page") if x["role"] == "AXButton"
                                       and x["name"].startswith(playlist) and x["name"].endswith("Edit details")), None), 5)
    return edit and press("Spotify", edit) and wait_until(lambda: menu_item(["Name"], "AXTextField"), 5)


def close_details():
    """Close "Edit details" without saving. A press can miss while the box is still opening, so make sure it's gone."""
    def closed():
        if not menu_item(["Edit details"], "AXHeading"):
            return True
        close = menu_item(["Close"], "AXButton")
        if close:
            press("Spotify", close)
        return False

    return bool(wait_until(closed, 6))


def new_playlist(name):
    """Make an empty private playlist with this name. Returns None if it worked, or a sentence saying what went wrong."""
    before = page_title()
    create = menu_item(["Create"], "AXButton")
    choice = create and press("Spotify", create) and wait_for_page(lambda: menu_item(["Playlist"], "AXMenuItem"), 5)
    if not choice or not press("Spotify", choice):
        return "Couldn't open Spotify's Create menu, so no playlist was made."

    # Spotify makes it right away as "My Playlist #25" and opens it, so it has to be renamed after
    def made():
        title = page_title()
        return title if title != before and title.startswith("My Playlist #") else None

    made_as = wait_for_page(made, 8)
    if not made_as:
        return "Pressed create, but can't tell if Spotify made the playlist. Check Spotify."
    box = open_details(made_as)
    # new playlists start public, and Rori wants them private
    private = box and menu_item(["Make private"], "AXButton")
    if private and press("Spotify", private):
        wait_until(lambda: menu_item(["Make public"], "AXButton"), 3)
        box = menu_item(["Name"], "AXTextField")
    if box and type_into("Spotify", box, name[:100]):  # typing ends with Return, which saves it
        if wait_for_page(lambda: page_title() == name[:100].strip(), 6):
            if wait_for_page(lambda: any(x["name"] == "Private Playlist" for x in read_part("page")), 4):
                return None
            return f"Made a new playlist called {name}, but it might still be public. Check Spotify."
    close_details()
    return f"Made a new playlist but couldn't name it, so it's called {made_as}."


@put_back
def make_playlist(name):
    """Make an empty playlist, so Rori can add songs to it later."""
    global last_playlist, last_opened
    name = name.strip()
    if no_name(name):
        return "No playlist was made, because it needs a name. Ask what to call it."
    if not spotify_ready():
        return "Couldn't read Spotify, so no playlist was made."
    # the sidebar only shows some playlists, so check the full list too. That one needs a song to open
    names = [re.split(r" (?:Mixed p|P)laylist \u2022 ", x["name"])[0] for x in read_part("Your Library") if "laylist \u2022 " in x["name"]]
    track = now_playing()[1]
    if track and simplify(name) not in map(simplify, names):
        playlists, close = playlist_menu(current_song_id(), track)
        names += [x["name"] for x in playlists or []]
        close()
    if simplify(name) in map(simplify, names):
        return f"Rori already has a playlist called {spoken(name)}, so no new one was made."
    last_playlist = last_opened = name
    return new_playlist(name) or f"Made a new private playlist called {name}. It's empty for now."


def playlist_menu(song_id, track):
    """Open "Add to playlist" for the song that's playing. Returns (the menu's playlists, a function that closes it).
    It goes through search because that menu has every playlist, and the one in the bottom bar only has some."""
    title, _, artist = track.rpartition(" by ")
    album = run_applescript('tell application "Spotify" to return album of current track').stdout.strip()

    def options(page):
        same_song = []
        for row in (x for x in page if x["role"] == "AXRow"):
            inside = list(everything([row]))
            more = next((x for x in inside if x["role"] == "AXPopUpButton" and x["name"].startswith("More options")), None)
            link = next((x for x in inside if "/track/" in x["url"]), None)
            if not more or not link:
                continue
            if link["url"].split("?")[0].endswith("/track/" + song_id):
                return more
            # one song can have a few IDs, like the single and the album version, and search may not show the one
            # that's playing. The whole title has to match, so a remix or live version never counts
            artists = [simplify(x["name"]) for x in inside if "/artist/" in x["url"]]
            if link["name"].strip().lower() == title.strip().lower() and simplify(artist) in artists:
                same_album = any("/album/" in x["url"] and simplify(x["name"]) == simplify(album) for x in inside)
                same_song.append((same_album, more))
        return max(same_song, key=lambda found: found[0])[1] if same_song else None

    def close():
        if menu_item(["Add to playlist"], "AXMenuItem"):
            again = menu_item([button["name"]], "AXPopUpButton")  # pressing it a second time closes it
            if again:
                press("Spotify", again)

    last = None

    def playlists():
        items = [x for x in read_spotify() if x["role"] == "AXMenuItem"]
        start = next((i for i, x in enumerate(items) if x["name"] == "New playlist"), None)
        nonlocal last
        now = items[start + 1:] if start is not None else None
        settled, last = now and now == last, now  # the list moves while it loads, so wait until two looks match
        return now if settled else None

    button = search_spotify(f"{title} {artist}", options)
    if not button or not press("Spotify", button):
        return None, lambda: None
    add = wait_for_page(lambda: menu_item(["Add to playlist"], "AXMenuItem"), 5)
    if not add or not press("Spotify", add):
        close()
        return None, close
    return wait_for_page(playlists, 5), close


@put_back
def add_to_playlist(name):
    """Add the song that's playing to one of Rori's playlists, and make the playlist if there isn't one."""
    global last_playlist, last_opened
    name = re.sub(r"\s+playlist$", "", name.strip(), flags=re.I)
    if simplify(name).removeprefix("my ") in ("liked songs", "liked", "likes", "saved songs", "favorites"):
        return like_current_song()
    if no_name(name):
        return "Nothing was added, because it's not clear which playlist. Ask which one."
    state, track = now_playing() if run_applescript('application "Spotify" is running').stdout.strip() == "true" else ("", "")
    if state not in ("playing", "paused") or not track:
        return "Nothing is playing, so there's no song to add."
    # remember the song now, in case the next one starts while this is working
    song_id = current_song_id()
    if now_playing()[1] != track:
        return "The song changed just then, so nothing was added. Ask again."
    if not spotify_ready():
        return "Couldn't read Spotify, so nothing was added."

    playlists, close = playlist_menu(song_id, track)
    if playlists is None:
        return f"Couldn't open Spotify's playlist menu for {track}, so nothing was added."
    found = match_playlist([x["name"] for x in playlists], name)
    is_new = not found
    last_playlist = last_opened = found or name
    if is_new:
        close()
        problem = new_playlist(name)
        if problem:
            return f"{problem} {track} wasn't added."
        found = name[:100].strip()
        playlists, close = playlist_menu(song_id, track)
    # Spotify either says "Added to gym" or asks about a song that's already there
    def answer():
        items = read_spotify()
        no = next((x for x in items if x["role"] == "AXButton" and simplify(x["name"]) == "dont add"), None)
        return no or next((x for x in items if x["role"] == "AXStaticText" and x["name"].rstrip(".") == "Added to " + found.rstrip(".")), None)

    # a press can miss, mostly right after a playlist is made. Trying again is safe, because Spotify asks before adding a song twice
    pressed = False
    for attempt in range(2):
        if attempt:
            close()
            playlists, close = playlist_menu(song_id, track)
        item = next((x for x in playlists or [] if x["name"] == found), None)
        if not item or not press("Spotify", item):
            continue
        said = wait_for_page(answer, 5)
        if said and said["role"] == "AXButton":
            press("Spotify", said)
            if not pressed:
                return f"{track} is already in Rori's playlist {spoken(found)}."
        if said:
            return f"Added {track} to Rori's {'new ' if is_new else ''}playlist {spoken(found)}."
        pressed = True
    close()
    if pressed:
        return f"Pressed add for {track}, but can't tell if it went into {spoken(found)}. Check Spotify."
    return (f"Made a new playlist called {found}, but c" if is_new else "C") + f"ouldn't add {track} to it."


last_opened = ""  # also counts playlists that were only played. Just for renaming, so "delete that playlist" never means one of those
last_playlist = ""  # so "remove the songs from it" works after ODIN just used a playlist


def library_filter(words):
    """Type into the sidebar's own search box. It's hidden until its button is pressed."""
    def box():
        return next((x for x in read_spotify() if x["role"] == "AXTextField" and x["name"].startswith("Type to filter")), None)
    found = box()
    if not found:
        button = menu_item(["Search in Your Library"], "AXButton")
        found = button and press("Spotify", button) and wait_until(box, 3)
    return bool(found) and type_into("Spotify", found, words)


def clear_library_filter():
    """Empty that box again, so Rori's sidebar looks the way it did."""
    items = read_spotify()
    box = next((x for x in items if x["role"] == "AXTextField" and x["name"].startswith("Type to filter")), None)
    # Spotify's main search box has a button with the same name, so take the one sitting next to this box
    clear = box and next((x for x in items if x["name"] == "Clear search field" and x["path"][:len(box["path"]) - 2] == box["path"][:-2]), None)
    if clear:
        press("Spotify", clear)


def no_name(name):
    """True for "my playlist" and the like. "my" would match a playlist called My Deer."""
    words = set(simplify(name).split())
    return words <= {"my", "the", "a", "an", "this", "that", "new", "playlist", "one", "it"}


def open_playlist(name, exact=False):
    """Open one of Rori's playlists. Returns (its name, None), or (None, a sentence saying why not)."""
    if no_name(name):
        return None, "It's not clear which playlist, so nothing was removed. Ask which one."
    def buttons():
        library = read_part("Your Library")
        return {re.split(r" (?:Mixed p|P)laylist \u2022 ", x["name"])[0].removesuffix(" Pinned").removesuffix(" Downloaded"): x
                for x in library if x["role"] == "AXButton" and "laylist \u2022 " in x["name"]}

    def find():
        shown = buttons()
        found = match_playlist(shown, name)
        return (found, shown[found]) if found else None

    def opened():
        return any(is_part(x, "page") and x["name"].startswith(found + " - playlist by ") for x in read_part("page"))

    hit, filtered = find(), False
    if not hit:  # the sidebar only shows some of them
        filtered = library_filter(name)
        hit = filtered and wait_for_page(find, 4)
    try:
        if not hit:
            return None, f"Rori doesn't have a playlist called {name}, so nothing was removed."
        found, button = hit
        if exact and simplify(found) != simplify(name):
            return None, f"There's no playlist called {name}. The closest is {spoken(found)}. Nothing was removed, so say its exact name to empty it."
        if not press("Spotify", button) or not wait_for_page(opened, 6):
            return None, f"Couldn't open {spoken(found)}, so nothing was removed."
        return found, None
    finally:
        if filtered:
            clear_library_filter()


def playlist_songs(playlist):
    """The songs on an open playlist's page, as [(title by artists, its options button)]."""
    page = read_part("page")
    if not any(is_part(x, "page") and x["name"].startswith(playlist + " - playlist by ") for x in page):
        return None  # Rori clicked away, so stop
    # Spotify's recommendations are in a different table, so they're never touched
    table = next((x for x in page if x["role"] == "AXTable" and x["name"] == playlist), None)
    return [(x["name"].removeprefix("More options for "), x) for x in everything([table] if table else [])
            if x["role"] == "AXPopUpButton" and x["name"].startswith("More options for ")]


def remove_row(playlist, options):
    """Press "Remove from this playlist" for one song, and check that it's gone."""
    before = len(playlist_songs(playlist) or [])
    if not press("Spotify", options):
        return False
    remove = wait_for_page(lambda: menu_item(["Remove from this playlist"], "AXMenuItem"), 4)
    if not remove:
        press("Spotify", options)  # close the menu
        return False
    if not press("Spotify", remove):
        return False

    def gone():
        songs = playlist_songs(playlist)
        return songs is not None and (len(songs) < before or options["name"] not in [x["name"] for _, x in songs])

    return bool(wait_for_page(gone, 5))


@put_back
def remove_from_playlist(name="", everything_in_it=False):
    """Take the song that's playing out of a playlist, or every song. The playlist itself stays."""
    global last_playlist, last_opened
    name = name or last_playlist
    if not name:
        return "It's not clear which playlist, so nothing was removed. Ask which one."
    track = "" if everything_in_it else whats_playing().partition(": ")[2].rstrip(".")
    if not everything_in_it and not track:
        return "Nothing is playing, so there's no song to remove."
    if not spotify_ready():
        return "Couldn't read Spotify, so nothing was removed."
    # emptying can't be undone, so a typo must never pick a different playlist
    playlist, problem = open_playlist(name, exact=everything_in_it)
    if problem:
        return problem
    last_playlist = last_opened = playlist
    loaded = wait_for_page(lambda: playlist_songs(playlist), 5)
    if not loaded:
        return f"{spoken(playlist)} is already empty, or its songs didn't load. Nothing was removed."

    if not everything_in_it:
        title, _, artist = track.rpartition(" by ")
        match = next((x for song, x in loaded if song.lower().startswith(f"{title} by ".lower())
                      and simplify(artist) in simplify(song.rpartition(" by ")[2])), None)
        if not match:
            return f"{track} isn't in {spoken(playlist)}, as far as I can see. Nothing was removed."
        if remove_row(playlist, match):
            return f"Removed {track} from Rori's playlist {spoken(playlist)}."
        return f"Couldn't remove {track} from {spoken(playlist)}."

    removed, misses = 0, 0
    while misses < 3:
        songs = playlist_songs(playlist)
        if songs is None:
            break
        if not songs:
            # the list can look empty while it loads, so make sure before saying it's done
            if wait_for_page(lambda: playlist_songs(playlist), 2):
                continue
            return f"Removed all {removed} songs from Rori's playlist {spoken(playlist)}. The playlist is still there." if removed != 1 \
                else f"Removed the only song from Rori's playlist {spoken(playlist)}. The playlist is still there."
        if remove_row(playlist, songs[0][1]):
            removed, misses = removed + 1, 0
        else:
            misses += 1
    return f"Removed {removed} songs from {spoken(playlist)}, then got stuck, so some are still there."


# the ones people ask for most. Unicode's own names are odd ("HEAVY BLACK HEART"), so these come first
EMOJIS = {"mountain": "\U0001F3D4", "heart": "\u2764\ufe0f", "red heart": "\u2764\ufe0f", "fire": "\U0001F525", "sun": "\U0001F31E", "moon": "\U0001F319",
          "star": "\u2B50", "car": "\U0001F697", "rain": "\U0001F327\ufe0f", "music": "\U0001F3B5", "crying": "\U0001F62D", "sad": "\U0001F622",
          "happy": "\U0001F60A", "skull": "\U0001F480", "flower": "\U0001F338", "gym": "\U0001F4AA", "beach": "\U0001F3D6\ufe0f", "night": "\U0001F303",
          "party": "\U0001F389", "snow": "\u2744\ufe0f", "cloud": "\u2601\ufe0f", "lightning": "\u26A1", "wave": "\U0001F30A", "headphones": "\U0001F3A7"}


def find_emoji(words):
    """"mountain" -> the mountain emoji, or None. If Rori typed a real emoji, that's the answer."""
    if words and all(unicodedata.category(c) in ("So", "Mn", "Cf", "Sk") for c in words):
        return words
    want = simplify(words)
    if want in EMOJIS or want.removesuffix("s") in EMOJIS:
        return EMOJIS.get(want) or EMOJIS[want.removesuffix("s")]
    found = [(name, chr(n)) for n in range(0x1F300, 0x1FAFF) if (name := unicodedata.name(chr(n), ""))
             and want and set(want.upper().split()) <= set(name.replace("-", " ").split())]
    return min(found, key=lambda pair: len(pair[0]))[1] if found else None


@put_back
def rename_playlist(name="", new_name="", emoji=""):
    """Change a playlist's name, or add an emoji to the end of it. With no name, it's the last playlist Rori used."""
    global last_playlist, last_opened
    name = name or last_opened or last_playlist
    if not name:
        return "Which playlist? Say it with the name, like: add a mountain emoji to my gym playlist."
    if simplify(name).removeprefix("my ") in ("liked songs", "liked", "likes", "saved songs", "your episodes"):
        return "Spotify doesn't let anyone rename that one."
    symbol = find_emoji(emoji) if emoji else ""
    if emoji and not symbol:
        return f"I don't know a {emoji} emoji, so nothing was renamed. You can paste the emoji itself instead."
    if not spotify_ready():
        return "Couldn't read Spotify, so nothing was renamed."
    playlist, problem = open_playlist(name)
    if problem:
        return problem.replace("removed", "renamed")
    new = f"{new_name.strip() or playlist} {symbol}".strip()
    if new == playlist or (symbol and not new_name and playlist.rstrip("\ufe0f").endswith(symbol.rstrip("\ufe0f"))):
        return f"{spoken(playlist)} already has that name, so nothing changed."
    if len(new) > 100:
        return "Spotify only allows 100 characters in a name, so nothing was renamed."
    box = open_details(playlist)
    if not box:
        return f"Couldn't edit {spoken(playlist)}. It may be someone else's playlist."
    if type_into("Spotify", box, new) and wait_for_page(lambda: page_title() == new, 6):  # typing ends with Return, which saves it
        last_playlist = last_opened = new
        return f"Added the {emoji} emoji to {spoken(playlist)}." if symbol and not new_name else f"Renamed {spoken(playlist)} to {new}."
    close_details()
    return f"Tried to rename {spoken(playlist)}, but can't tell if it worked. Check Spotify."


@put_back
def delete_playlist(name=""):
    """Delete one of Rori's playlists. Needs its exact name, because it can't be undone from here."""
    global last_playlist, last_opened
    name = name or last_playlist
    if not name:
        return "It's not clear which playlist, so nothing was deleted. Ask which one."
    if simplify(name).removeprefix("my ") in ("liked songs", "liked", "likes", "saved songs"):
        return "Liked Songs can't be deleted."
    if not spotify_ready():
        return "Couldn't read Spotify, so nothing was deleted."
    playlist, problem = open_playlist(name, exact=True)
    if problem:
        return problem.replace("removed", "deleted").replace("to empty it", "to delete it")

    options = wait_for_page(lambda: next((x for x in read_part("page") if x["role"] == "AXPopUpButton"
                                          and x["name"] == "More options for " + playlist), None), 5)
    if not options or not press("Spotify", options):
        return f"Couldn't open the menu for {spoken(playlist)}, so it wasn't deleted."
    delete = wait_for_page(lambda: menu_item(["Delete"], "AXMenuItem"), 4)
    if not delete or not press("Spotify", delete):
        press("Spotify", options)  # close the menu
        return f"Spotify won't let me delete {spoken(playlist)}. It may be someone else's playlist."
    # Spotify's own "are you sure" button has the playlist's name in it, so this can't delete a different one
    sure = wait_until(lambda: menu_item([f"Delete {playlist}?"], "AXButton"), 5)
    if not sure or not press("Spotify", sure):
        cancel = menu_item(["Cancel"], "AXButton")
        if cancel:
            press("Spotify", cancel)
        return f"Couldn't confirm it in Spotify, so {spoken(playlist)} wasn't deleted."

    def gone():
        library = read_part("Your Library")
        return library and library[0]["name"] == "Your Library" and not any(
            x["name"].startswith(playlist + " ") and "laylist \u2022 " in x["name"] for x in library)

    # look twice, because the sidebar can flicker while it reloads
    if wait_for_page(gone, 8) and not time.sleep(0.5) and wait_for_page(gone, 4):
        if last_playlist == playlist:
            last_playlist = ""
        if last_opened == playlist:
            last_opened = ""
        return f"Deleted Rori's playlist {spoken(playlist)}."
    return f"Pressed delete on {spoken(playlist)}, but it still shows in Spotify. Check there."


def wake_spotify():
    """If Spotify is already open, get it sharing its labels early, because the first time can be slow."""
    if run_applescript('application "Spotify" is running').stdout.strip() == "true":
        show_labels()


FULL_CREDITS = " Full credits, where each name is followed by their roles: "


def people_with(roles, texts):
    """The names that have any of these roles, from a list like ["Nick", "Mixing Engineer", "Producer", "Ted", "Engineer"]."""
    names, name = [], None
    for text in texts:
        if text.split()[-1] not in ("Writer", "Composer", "Lyricist", "Producer", "Engineer", "Arranger", "Programmer", "Editor", "Mixer"):
            name = text  # not a role, so it's the next person
        elif text in roles and name and name not in names:
            names.append(name)
    return names


def in_words(names):
    return " and ".join(filter(None, [", ".join(names[:-1]), names[-1]]))


def who_made_it(track, sections):
    """One plain sentence about the writers and producers, so the model can't mix them up."""
    writers = people_with(("Writer", "Lyricist", "Composer"), sections.get("Composition & Lyrics", []))
    producers = people_with(("Producer",), sections.get("Production & Engineering", []))
    parts = [f"{did} by {in_words(names)}" for did, names in (("written", writers), ("produced", producers)) if names]
    return f"{track} was {', and '.join(parts)}." if parts else f"Spotify doesn't list a writer or producer for {track}."


CREDIT_SECTIONS = ("Artist", "Composition & Lyrics", "Production & Engineering", "Performers", "Sources")


@put_back
def song_credits():
    """Who made the song that's playing: artists, writers, producers, performers and label, from Spotify's Credits."""
    state, track = now_playing() if run_applescript('application "Spotify" is running').stdout.strip() == "true" else ("", "")
    if state not in ("playing", "paused") or not track:
        return "Nothing is playing, so there are no credits to read."
    if not spotify_ready():
        return CANT_READ
    # credits live in the Now playing view on the right. Open it if it's closed
    # (the Queue panel shares that spot, so it may be showing instead)
    for attempt in range(2):
        if menu_item(["Credits"], "AXHeading"):
            break
        view = menu_item(["Now playing view"], "AXButton")
        if view and press("Spotify", view) and wait_for_page(lambda: menu_item(["Credits"], "AXHeading"), 8):
            break
    else:
        return f"Couldn't open Spotify's credits for {track}."
    show_all = wait_for_page(lambda: menu_item(["Show all"], "AXButton"), 10)
    if not (show_all and press("Spotify", show_all)):
        return f"Couldn't open Spotify's credits for {track}."

    def credits():
        items = read_spotify()
        box = next((x for x in items if x["role"] == "AXGroup" and x["name"] == "Credits"), None)
        if not box:
            return None
        texts = [x["name"].strip() for x in everything([box]) if x["role"] == "AXStaticText" and x["name"].strip()]
        return texts if "Artist" in texts else None

    texts = wait_for_page(credits, 6)
    close = menu_item(["Close"], "AXButton")
    if close:
        press("Spotify", close)
    if not texts:
        return f"Couldn't read the credits for {track}."
    # "Artist, Adam Brock, Main Artist, Composition & Lyrics, ..." -> one line per section
    lines, current = [], None
    for text in texts[texts.index("Artist"):]:
        if text in ("Report error", "•"):
            continue
        if text in CREDIT_SECTIONS:
            current = ["Label" if text == "Sources" else text]
            lines.append(current)
        elif current:
            current.append(text)
    words = ". ".join(f"{line[0]}: {', '.join(line[1:])}" for line in lines if len(line) > 1)
    summary = who_made_it(track, {line[0]: line[1:] for line in lines})
    return f"{summary}{FULL_CREDITS}{words}."


def about_song():
    """What Spotify knows about the song that's playing: its album, and who wrote and produced it."""
    playing = whats_playing()
    if not playing.startswith("Spotify is now "):
        return playing
    track = playing.partition(": ")[2].rstrip(".")
    title, _, artist = track.rpartition(" by ")
    album = run_applescript('tell application "Spotify" to return album of current track').stdout.strip()
    about = f"This is {track}"
    if album:
        about += ", a single" if simplify(album) == simplify(title) else f", from {album}"
    try:
        credits = song_credits()
    except PermissionError as error:
        return f"{about}. I couldn't look up who made it: {error}"
    # if the credits didn't load, the album is still worth saying
    made_by = credits.split(FULL_CREDITS)[0] if FULL_CREDITS in credits else "I couldn't load who wrote or produced it."
    return f"{about}. {made_by}"


def up_next(count=4):
    """The next few songs in Spotify's queue, read from the Queue panel on the right."""
    def songs():
        items = read_spotify()
        start = next((i for i, x in enumerate(items) if x["role"] == "AXHeading" and x["name"].startswith("Next from")), None)
        if start is None:
            return None
        found = []
        for x in items[start:]:
            if x["role"] == "AXRow" and x["name"]:
                if len(found) == count:
                    break
                found.append([x["name"], ""])
            elif x["role"] == "AXLink" and "/artist/" in x["url"] and found and not found[-1][1]:
                found[-1][1] = x["name"]
        return found or None

    coming = songs()
    if not coming:
        # the Queue panel is closed, so open it
        button = menu_item(["Queue"], "AXCheckBox")
        coming = button and press("Spotify", button) and wait_for_page(songs, 5)
    # Queue and Now playing (where the credits are) share one panel, so switch it back
    view = menu_item(["Now playing view"], "AXButton")
    if view:
        press("Spotify", view)
    return [f"{title} by {artist}" if artist else title for title, artist in coming or []]


@put_back
def play_similar():
    """Play Spotify's radio for the song that's playing: songs Spotify picks as similar to it."""
    state, track = now_playing() if run_applescript('application "Spotify" is running').stdout.strip() == "true" else ("", "")
    if state not in ("playing", "paused") or not track:
        return "Nothing is playing, so there's no song to find similar ones for. Ask Rori for a song to start from."
    if not spotify_ready():
        return CANT_READ
    title = track.rsplit(" by ", 1)[0]

    def find(page):
        # Spotify makes a playlist called "<song> Radio" for every song
        for row in page:
            if row["role"] == "AXRow" and simplify(row["name"]) == simplify(title + " Radio"):
                return next((x for x in everything([row]) if x["role"] == "AXButton"
                             and x["name"].split(" ")[0] in ("Play", "Pause")), None)
        return None

    button = search_spotify(title, find)
    if not button:
        return f"Couldn't find Spotify's radio for {track}. Nothing new is playing."
    if button["name"].startswith("Play"):
        if not press("Spotify", button):
            return "Couldn't press play, so nothing new is playing."
        wait_until(lambda: now_playing()[0] == "playing", 6)
    # the radio starts with the song Rori was already on, so move to the first new one
    if settled_track() == track:
        run_applescript('tell application "Spotify" to next track')
    now = settled_track() or now_playing()[1]
    coming = [song for song in up_next(5) if song != now][:4]
    later = f" Coming up after it: {'; '.join(coming)}." if coming else ""
    return f"Spotify is now playing: {now}, from Spotify's radio of songs like {track}.{later}"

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
        "description": "Play music by an artist when Rori names an artist but no song, like 'play some Deftones' or 'play Deftones from my liked songs'. If Rori wants their liked songs but names no artist, use play_liked_songs instead.",
        "parameters": {
            "type": "object",
            "properties": {
                "artist": {"type": "string", "description": "The artist's name, e.g. Deftones"},
                "liked_only": {"type": "boolean", "description": "Only include this, as true, if Rori asks for their liked or saved songs. Otherwise leave it out."},
                "rank": {"type": "integer", "description": "Only include this if Rori asks for a song by popularity, e.g. 2 for 'second most popular' or 1 for 'top song'. Otherwise leave it out."},
            },
            "required": ["artist"],
        },
    },
}

PLAY_LIKED_SONGS_TOOL = {
    "type": "function",
    "function": {
        "name": "play_liked_songs",
        "description": "Shuffle all of Rori's own liked (saved) songs. Use this when Rori wants their liked songs, saved songs or likes and doesn't name an artist, like 'play my liked songs'.",
        "parameters": {"type": "object", "properties": {}},
    },
}


# whats_playing has no description for the model on purpose: more tools made it worse at picking the others.


PLAY_PLAYLIST_TOOL = {
    "type": "function",
    "function": {
        "name": "play_playlist",
        "description": "Play a playlist by its name, like 'play my gym playlist' or 'play Today's Top Hits'. Looks in Rori's own playlists first.",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Only the playlist's name, e.g. gym"},
                "everywhere": {"type": "boolean", "description": "Only include this, as true, if Rori asks for a public or Spotify playlist, not their own."},
            },
            "required": ["name"],
        },
    },
}


LIKE_TOOL = {
    "type": "function",
    "function": {
        "name": "like_current_song",
        "description": "Add the song that's playing right now to Rori's liked songs.",
        "parameters": {"type": "object", "properties": {}},
    },
}


UNLIKE_TOOL = {
    "type": "function",
    "function": {
        "name": "unlike_current_song",
        "description": "Remove the song that's playing right now from Rori's liked songs, like 'remove this song' or 'unlike it'.",
        "parameters": {"type": "object", "properties": {}},
    },
}


CREDITS_TOOL = {
    "type": "function",
    "function": {
        "name": "song_credits",
        "description": "Get who made the song that's playing: producers, writers, performers and label. Use it when Rori asks who produced, wrote or made the song.",
        "parameters": {"type": "object", "properties": {}},
    },
}


SIMILAR_TOOL = {
    "type": "function",
    "function": {
        "name": "play_similar",
        "description": "Play songs similar to the one that's playing, using Spotify's song radio. Use it when Rori asks for recommendations or songs like this one.",
        "parameters": {"type": "object", "properties": {}},
    },
}


LIKED_BY_TOOL = {
    "type": "function",
    "function": {
        "name": "liked_songs_by",
        "description": "List which songs by an artist are in Rori's liked songs, without playing anything. Use it for questions like 'what songs by Labi Siffre do I have liked?'",
        "parameters": {
            "type": "object",
            "properties": {"artist": {"type": "string", "description": "The artist's name, e.g. Labi Siffre"}},
            "required": ["artist"],
        },
    },
}

MAKE_PLAYLIST_TOOL = {
    "type": "function",
    "function": {
        "name": "make_playlist",
        "description": "Make a new empty playlist in Spotify",
        "parameters": {"type": "object", "properties": {
            "name": {"type": "string", "description": "What to call it, e.g. gym"}}, "required": ["name"]},
    },
}

ADD_TO_PLAYLIST_TOOL = {
    "type": "function",
    "function": {
        "name": "add_to_playlist",
        "description": "Add the song that's playing now to one of Rori's playlists. It makes the playlist if there isn't one",
        "parameters": {"type": "object", "properties": {
            "name": {"type": "string", "description": "The playlist's name, e.g. gym"}}, "required": ["name"]},
    },
}


# main.py only shows this one to the model when Rori is talking about a playlist's name, so it can't get in the way of the others
RENAME_SCHEMA = {
    "type": "function",
    "function": {
        "name": "rename_playlist",
        "description": "Change the name of one of Rori's playlists, or add an emoji to its name. This really works, so use it instead of saying you can't.",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "The playlist's name now, e.g. gym. Leave it out if Rori didn't say one."},
                "new_name": {"type": "string", "description": "The new name, only if Rori wants different words"},
                "emoji": {"type": "string", "description": "What the emoji is, in words, e.g. mountain"},
            },
        },
    },
}


def about_renaming(text):
    """Is this message about changing a playlist's name?"""
    said = text.lower()
    return "playlist" in said and bool(re.search(r"\b(?:emoji|rename|retitle|title|titled|name|change|update|call)", said)) \
        and not re.search(r"\b(?:make|create|start|new)\b", said)
