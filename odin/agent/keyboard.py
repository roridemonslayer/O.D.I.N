"""Keeps Rori's typing in one piece, even if they start typing while ODIN is still talking."""
import atexit
import sys
import termios
import threading
import time

try:
    import readline  # just importing it lets input() show early typing, and adds arrow keys
except ImportError:
    readline = None

asking = ""  # the prompt, while ODIN is waiting for Rori to type
last = ""  # what Rori typed last
lock = threading.Lock()


def show_typing(on):
    if not sys.stdin.isatty():
        return
    settings = termios.tcgetattr(sys.stdin)
    if on:
        settings[3] |= termios.ECHO
    else:
        settings[3] &= ~termios.ECHO
    termios.tcsetattr(sys.stdin, termios.TCSADRAIN, settings)


def ask(prompt):
    """Like input(), but anything typed early shows up after the prompt, so it can be seen and fixed."""
    global asking, last
    show_typing(True)
    asking = prompt
    try:
        text = last = input(prompt)
    finally:
        with lock:
            asking = ""
    show_typing(False)  # so typing doesn't get mixed into ODIN's reply
    return text


def typing():
    """True if Rori has started typing. At a new prompt, the Mac still reports the last line, so that one doesn't count."""
    line = readline.get_line_buffer().rstrip("\n") if readline else ""
    return bool(line) and line != last


def alert(line, first=None):
    """Say something while Rori's prompt is open, then put the prompt back. False if now is a bad time.
    Never in the middle of typing, so half a sentence can't turn into a reply to someone."""
    with lock:
        if not asking or typing():
            return False
        if first:
            first()
        print(f"\r\033[K{line}\n{asking}", end="", flush=True)  # \033[K clears the old prompt
        return True


def alert_soon(line):
    while not alert(line):
        time.sleep(1)


atexit.register(show_typing, True)  # always give the terminal back the way it was
