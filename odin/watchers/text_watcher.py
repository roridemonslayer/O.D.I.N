import json
import sqlite3
import sys
import time
from pathlib import Path

sys.path.append("../tools")
import keyboard
import text_tools
import texting

# Notices new texts and tells Rori, without being asked. This is ODIN's first watcher.
# Messages keeps every text in a database file, so this looks for new rows every few seconds.
# It only reads. With Do Not Disturb on, only the people Rori picked get through.

DATABASE = Path.home() / "Library/Messages/chat.db"
FOCUS = Path.home() / "Library/DoNotDisturb/DB/Assertions.json"
EVERY = 3  # seconds between checks
TOO_OLD = 600  # iCloud sometimes adds old texts late. Those aren't news
APPLE_START = 978307200  # Apple counts time from 2001, not 1970


def read_body(body):
    """Newer Macs store most texts inside a packed format. The words come right after their length."""
    if not body or b"NSString" not in body:
        return ""
    body = body.split(b"NSString", 1)[1][5:]
    length, start = body[0], 1
    if length == 0x81:  # too long for one byte, so the next 2 hold the length
        length, start = int.from_bytes(body[1:3], "little"), 3
    elif length == 0x82:
        length, start = int.from_bytes(body[1:5], "little"), 5
    return body[start:start + length].decode("utf8", "replace")


def open_database():
    return sqlite3.connect(f"file:{DATABASE}?mode=ro", uri=True, timeout=5)  # ro = read only


def newest():
    """The last text's number. Anything higher is new."""
    database = open_database()
    try:
        return database.execute("select coalesce(max(ROWID), 0) from message").fetchone()[0]
    finally:
        database.close()


def new_texts(after):
    """Unread texts from other people since last time: [(number, address, chat id, words)]. No group chats or reactions."""
    database = open_database()
    try:
        rows = database.execute("""
            select m.ROWID, h.id, c.guid, m.text, m.attributedBody from message m
            join handle h on h.ROWID = m.handle_id
            join chat_message_join j on j.message_id = m.ROWID
            join chat c on c.ROWID = j.chat_id
            where m.ROWID > ? and m.is_from_me = 0 and m.is_read = 0 and c.style = 45
              and m.item_type = 0 and m.associated_message_type = 0 and m.date / 1000000000 > ?
            order by m.ROWID""", (after, time.time() - APPLE_START - TOO_OLD)).fetchall()
    finally:
        database.close()
    return [(number, address, chat, text or read_body(body)) for number, address, chat, text, body in rows]


def dnd_on():
    """True if Do Not Disturb or any other Focus is on."""
    try:
        return any(part.get("storeAssertionRecords") for part in json.loads(FOCUS.read_text())["data"])
    except (OSError, ValueError, KeyError):
        return False


def gets_through(address):
    return not dnd_on() or text_tools.key(address) in {k for person in text_tools.picked() for k in person["keys"]}


def describe(words):
    # \ufffc stands for a photo or file. Odd characters are dropped, because they could mess up the terminal
    said = "".join(c for c in words.replace("\ufffc", "").replace("\n", " ") if c.isprintable()).strip()
    return f'"{said[:300]}{"..." if len(said) > 300 else ""}"' if said else "a photo or file"


class TextWatcher:
    def __init__(self):
        self.last = newest()
        self.told_quiet = False  # whether Rori knows nobody gets through right now
        self.held = {}  # texts Rori hasn't been told about yet: {chat: (address, [words])}

    def check(self):
        """Look for new texts, then tell Rori about one person if it's a good time."""
        # going quiet without saying so looks like ODIN is broken
        nobody = dnd_on() and not text_tools.picked()
        if not nobody:
            self.told_quiet = False
        elif not self.told_quiet:
            self.told_quiet = keyboard.alert("ODIN: A Focus is on and nobody's on your list, so I won't tell you about texts. "
                                             "To add someone, say: let Jordan through on dnd.")
        for number, address, chat, words in new_texts(self.last):
            self.last = max(self.last, number)
            if gets_through(address):
                self.held.setdefault(chat, (address, []))[1].append(describe(words))
        for chat, (address, words) in list(self.held.items()):
            if not texting.can_alert(address):
                continue
            name = text_tools.name_for(address)
            can_reply = "@" in address or len(text_tools.key(address)) >= 10  # not the short numbers that send codes
            line = f"{name[0].upper() + name[1:]} texted: {', then '.join(words)}.{' Want to reply?' if can_reply else ''}"
            # this fails while Rori is typing or ODIN is talking, so it gets tried again in a few seconds
            if keyboard.alert("ODIN: " + line, lambda: can_reply and texting.start_reply(name, address, chat)):
                del self.held[chat]
            break  # one person at a time, so it's always clear who a reply goes to


def watch_texts():
    """Runs in the background for as long as ODIN is open."""
    try:
        watcher = TextWatcher()
    except sqlite3.Error:
        keyboard.alert_soon("ODIN: I can't see your texts yet. In System Settings, go to Privacy and Security, then Full Disk Access, "
                            "switch on the app you're running me from, and restart that app.")
        return
    while True:
        time.sleep(EVERY)
        try:
            watcher.check()
        except (sqlite3.Error, text_tools.TextError):
            pass  # Messages may be busy writing. The next check picks it up
