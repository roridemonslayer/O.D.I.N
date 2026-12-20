"""Keeps Rori's typing in one piece, even if they start typing while ODIN is still talking."""
import atexit
import sys
import termios

try:
    import readline  # noqa: F401  just importing it lets input() show early typing, and adds arrow keys
except ImportError:
    pass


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
    show_typing(True)
    text = input(prompt)
    show_typing(False)  # so typing doesn't get mixed into ODIN's reply
    return text


atexit.register(show_typing, True)  # always give the terminal back the way it was
