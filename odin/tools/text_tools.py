import json
import subprocess
from pathlib import Path

# Finds people in Contacts and sends texts through the Messages app, both with AppleScript.
# The model never gets these as tools. Only agent/texting.py uses them, after Rori says yes.

GAP, NEXT = "\x1f", "\x1e"  # invisible characters nobody types, so names can't break the lists apart


class TextError(Exception):
    """Something went wrong, in words ODIN can say to Rori."""


def run_script(script, *args, app="Messages"):
    # args are passed separately, never pasted into the script, so quotes in a text can't break it
    try:
        done = subprocess.run(["osascript", "-", *args], input=script, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        raise TextError(f"{app} didn't answer in time.")
    if done.returncode == 0:
        return done.stdout.removesuffix("\n")
    if "-1743" in done.stderr or "not allowed" in done.stderr.lower() or "not authorized" in done.stderr.lower():
        raise TextError(f"Your Mac won't let me use {app} yet. In System Settings, go to Privacy and Security, then Automation "
                        f"(and Contacts), and switch on {app} for the app you're running me from.")
    raise TextError(f"{app} gave an error: {done.stderr.strip()[-150:]}")


JOIN = """
on join(theList)
    set AppleScript's text item delimiters to (character id 31)
    set joined to theList as text
    set AppleScript's text item delimiters to ""
    return joined
end join
"""


def all_people():
    """Everyone in Contacts: [{"id", "name", "nickname"}]"""
    out = run_script(JOIN + """
on run
    tell application "Contacts"
        set theIds to id of every person
        set theNames to name of every person
        set theNicknames to nickname of every person
    end tell
    return my join(theIds) & (character id 30) & my join(theNames) & (character id 30) & my join(theNicknames)
end run""", app="Contacts")
    ids, names, nicknames = [part.split(GAP) for part in out.split(NEXT)]
    if not len(ids) == len(names) == len(nicknames):
        raise TextError("I couldn't read your contacts properly, so I stopped.")
    blank = lambda text: "" if text == "missing value" else text
    return [{"id": i, "name": blank(n), "nickname": blank(k)} for i, n, k in zip(ids, names, nicknames) if i]


def addresses(person_id):
    """One person's phone numbers, or their emails if they have none: [(label, number)]"""
    out = run_script(JOIN + """
on run {personId}
    tell application "Contacts"
        set who to person id personId
        set a to label of phones of who
        set b to value of phones of who
        set c to value of emails of who
    end tell
    return my join(a) & (character id 30) & my join(b) & (character id 30) & my join(c)
end run""", person_id, app="Contacts")
    labels, phones, emails = [part.split(GAP) if part else [] for part in out.split(NEXT)]
    return list(zip(labels, phones)) or [("email", email) for email in emails]


def key(address):
    """"+1 (555) 123-4567" and "5551234567" are the same number."""
    if "@" in address:
        return address.lower()
    return "".join(c for c in address if c.isdigit())[-10:]


def open_chats():
    """Chats with one person that Messages already has: {number: chat id}. The id knows if it's iMessage or SMS."""
    out = run_script(JOIN + """
on run
    tell application "Messages" to set theIds to id of every chat
    return my join(theIds)
end run""")
    chats = {}
    for chat in out.split(GAP):
        if ";-;" in chat:  # group chats have ;+; instead
            chats.setdefault(key(chat.split(";-;", 1)[1]), chat)
    return chats


def send_text(address, message, chat=""):
    """Give the text to Messages. It can't tell us if it was delivered, only that Messages took it."""
    if "@" not in address and not address.startswith("+"):
        digits = "".join(c for c in address if c.isdigit())
        address = "+1" + digits if len(digits) == 10 else "+" + digits if len(digits) > 10 else digits
    run_script("""
on run {theAddress, theMessage, theChat}
    tell application "Messages"
        if theChat is not "" then
            send theMessage to chat id theChat
        else
            send theMessage to participant theAddress of (first account whose service type is iMessage)
        end if
    end tell
end run""", address, message, chat)


PICKED = Path(__file__).resolve().parent.parent / "dnd_people.json"  # stays on this Mac, it's in .gitignore


def picked():
    """The people who get through when Do Not Disturb is on: [{"name", "keys"}]"""
    try:
        return json.loads(PICKED.read_text())
    except (OSError, ValueError):
        return []


def save_picked(people):
    PICKED.write_text(json.dumps(people, indent=2))


names = {}  # {number: name}, so Contacts is only read again for a number it hasn't seen


def name_for(address):
    """"+15550001234" -> "Jordan", or "a number ending in 1234" if they're not in Contacts."""
    if key(address) not in names:
        unknown = address if "@" in address else f"a number ending in {key(address)[-4:]}"
        try:
            names.update(all_numbers())
        except TextError:
            return unknown
        names.setdefault(key(address), unknown)
    return names[key(address)]


def all_numbers():
    """Every number and email in Contacts, with whose it is."""
    out = run_script(JOIN + """
on run
    tell application "Contacts"
        set theNames to name of every person
        set thePhones to value of phones of every person
        set theEmails to value of emails of every person
    end tell
    set out to {}
    repeat with i from 1 to count of theNames
        set end of out to my join({item i of theNames} & (item i of thePhones) & (item i of theEmails))
    end repeat
    set AppleScript's text item delimiters to (character id 30)
    return out as text
end run""", app="Contacts")
    people = [person.split(GAP) for person in out.split(NEXT)]
    return {key(address): name for name, *addresses in people for address in addresses if address and name != "missing value"}
