import ctypes  # lets Python call code built into macOS
import subprocess
import time

# This file looks at apps and presses things in them. It uses Accessibility, the system screen readers use,
# which describes a window as a tree: window > group > row > button...

ax = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
PTR = ctypes.c_void_p
UTF8 = 0x08000100

# tell Python what each Mac function gives back and takes in
for lib, name, gives, takes in [
    (ax, "AXUIElementCreateApplication", PTR, [ctypes.c_int]),
    (ax, "AXUIElementCopyAttributeValue", ctypes.c_int, [PTR, PTR, ctypes.POINTER(PTR)]),
    (ax, "AXUIElementSetAttributeValue", ctypes.c_int, [PTR, PTR, PTR]),
    (ax, "AXUIElementPerformAction", ctypes.c_int, [PTR, PTR]),
    (ax, "AXUIElementSetMessagingTimeout", ctypes.c_int, [PTR, ctypes.c_float]),
    (ax, "AXUIElementCopyMultipleAttributeValues", ctypes.c_int, [PTR, PTR, ctypes.c_uint32, ctypes.POINTER(PTR)]),
    (cf, "CFArrayCreate", PTR, [PTR, ctypes.POINTER(PTR), ctypes.c_long, PTR]),
    (cf, "CFStringCreateWithCString", PTR, [PTR, ctypes.c_char_p, ctypes.c_uint32]),
    (cf, "CFStringGetCString", ctypes.c_bool, [PTR, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]),
    (cf, "CFURLGetString", PTR, [PTR]),
    (cf, "CFBooleanGetValue", ctypes.c_bool, [PTR]),
    (cf, "CFNumberGetValue", ctypes.c_bool, [PTR, ctypes.c_long, PTR]),
    (cf, "CFNumberGetTypeID", ctypes.c_ulong, []),
    (cf, "CFGetTypeID", ctypes.c_ulong, [PTR]),
    (cf, "CFStringGetTypeID", ctypes.c_ulong, []),
    (cf, "CFURLGetTypeID", ctypes.c_ulong, []),
    (cf, "CFArrayGetTypeID", ctypes.c_ulong, []),
    (cf, "CFArrayGetCount", ctypes.c_long, [PTR]),
    (cf, "CFArrayGetValueAtIndex", PTR, [PTR, ctypes.c_long]),
    (cf, "CFRelease", None, [PTR]),
    (cg, "CGEventCreateKeyboardEvent", PTR, [PTR, ctypes.c_uint16, ctypes.c_bool]),
    (cg, "CGEventKeyboardSetUnicodeString", None, [PTR, ctypes.c_ulong, PTR]),
    (cg, "CGEventPostToPid", None, [ctypes.c_int, PTR]),
]:
    function = getattr(lib, name)
    function.restype, function.argtypes = gives, takes

NAMES = {
    n: cf.CFStringCreateWithCString(None, n.encode(), UTF8)
    for n in ("AXRole", "AXDescription", "AXTitle", "AXValue", "AXURL", "AXChildren", "AXWindows", "AXMainWindow", "AXFocused", "AXPress",
              "AXARIARowCount")
}


# asking for all of these in one go is much faster than one at a time
WANTED = ("AXRole", "AXDescription", "AXTitle", "AXValue", "AXURL", "AXChildren")
LIST_RULES = ctypes.addressof(ctypes.c_char.in_dll(cf, "kCFTypeArrayCallBacks"))  # how a Mac list keeps its items
WANTED_LIST = cf.CFArrayCreate(None, (PTR * len(WANTED))(*[NAMES[n] for n in WANTED]), len(WANTED), LIST_RULES)

RETURN = 36  # the Return key's number on a Mac keyboard


def send_key(app_number, letter, key_number=0):
    # sent to one app only, so it can't end up in whatever Rori is typing somewhere else
    units = letter.encode("utf-16-le", "surrogatepass")
    for down in (True, False):
        key = cg.CGEventCreateKeyboardEvent(None, key_number, down)
        cg.CGEventKeyboardSetUnicodeString(key, len(units) // 2, units)
        cg.CGEventPostToPid(app_number, key)
        cf.CFRelease(key)


ax.AXIsProcessTrusted.restype = ctypes.c_bool


def allowed():
    """Whether macOS lets the app ODIN runs in (like VS Code or Terminal) read other apps."""
    return ax.AXIsProcessTrusted()


def read_app(app_name, item=None, action=None, words="", start=None):
    """Everything on an app's screen, as nested dicts. Empty list if it can't be read.

    If it's given an item and an action ("press", "count", "select" or "type"), it does that
    to the item instead, and returns True if it worked.
    With start (an item's path), it only reads that part of the window, which is much faster.
    None of this needs the app to be in front.
    """
    found = subprocess.run(["pgrep", "-x", app_name], capture_output=True, text=True).stdout.split()
    if not found:
        return False if item else []

    borrowed = []  # memory macOS lends us, handed back at the end

    def get(element, name):
        value = PTR()
        error = ax.AXUIElementCopyAttributeValue(element, NAMES[name], ctypes.byref(value))
        if error or not value.value:
            return None
        borrowed.append(value.value)
        return value.value

    def text(element, name):
        value = get(element, name)
        if value and cf.CFGetTypeID(value) == cf.CFURLGetTypeID():
            value = cf.CFURLGetString(value)
        if not value or cf.CFGetTypeID(value) != cf.CFStringGetTypeID():
            return ""
        buffer = ctypes.create_string_buffer(4096)
        cf.CFStringGetCString(value, buffer, 4096, UTF8)
        return buffer.value.decode(errors="replace")

    def children(element, name="AXChildren"):
        value = get(element, name)
        if not value or cf.CFGetTypeID(value) != cf.CFArrayGetTypeID():
            return []
        return [cf.CFArrayGetValueAtIndex(value, i) for i in range(cf.CFArrayGetCount(value))]

    def windows():
        # macOS doesn't list the window of a full-screen app you're not looking at,
        # but it still hands it over if asked for the app's main window
        main = get(app, "AXMainWindow")
        return [main] if main else children(app, "AXWindows")

    def name_of(element):
        return text(element, "AXDescription") or text(element, "AXTitle") or text(element, "AXValue")

    def as_text(value):
        if value and cf.CFGetTypeID(value) == cf.CFURLGetTypeID():
            value = cf.CFURLGetString(value)
        if not value or cf.CFGetTypeID(value) != cf.CFStringGetTypeID():
            return ""
        buffer = ctypes.create_string_buffer(4096)
        cf.CFStringGetCString(value, buffer, 4096, UTF8)
        return buffer.value.decode(errors="replace")

    def read(element, path):
        values = PTR()
        if ax.AXUIElementCopyMultipleAttributeValues(element, WANTED_LIST, 0, ctypes.byref(values)) or not values.value:
            return {"role": "", "name": "", "path": path, "url": "", "children": []}
        borrowed.append(values.value)
        role, description, title, value, url, kids = (cf.CFArrayGetValueAtIndex(values.value, i) for i in range(len(WANTED)))
        if not kids or cf.CFGetTypeID(kids) != cf.CFArrayGetTypeID():
            kids = None
        role = as_text(role)
        return {
            "role": role,
            "name": as_text(description) or as_text(title) or as_text(value),
            "path": path,  # directions to this item, e.g. 1st window > 3rd child > 2nd child
            "url": as_text(url) if role == "AXLink" else "",
            "children": [read(cf.CFArrayGetValueAtIndex(kids, i), path + (i,)) for i in range(cf.CFArrayGetCount(kids))]
                        if kids and len(path) < 60 else [],
        }

    app = ax.AXUIElementCreateApplication(int(found[0]))
    ax.AXUIElementSetMessagingTimeout(app, 3)
    try:
        if not item and start:
            options, element = windows(), None
            for step in start:
                if step >= len(options):
                    return []
                element = options[step]
                options = children(element)
            return [read(element, tuple(start))] if element else []
        if not item:
            return [read(window, (i,)) for i, window in enumerate(windows())]

        # follow the directions back to the item
        options, element = windows(), None
        for step in item["path"]:
            if step >= len(options):
                return False
            element = options[step]
            options = children(element)
        # the page may have changed, so never press unless it's still the same thing
        if not element or (text(element, "AXRole"), name_of(element)) != (item["role"], item["name"]):
            return False
        if action == "press":
            return ax.AXUIElementPerformAction(element, NAMES["AXPress"]) == 0

        if action == "count":
            number, value = ctypes.c_long(0), get(element, "AXARIARowCount")
            if value and cf.CFGetTypeID(value) == cf.CFNumberGetTypeID():
                cf.CFNumberGetValue(value, 4, ctypes.byref(number))  # 4 = a 64-bit number
            return number.value

        def select():
            return ax.AXUIElementSetAttributeValue(element, NAMES["AXFocused"], PTR.in_dll(cf, "kCFBooleanTrue")) == 0

        def selected():
            value = get(element, "AXFocused")
            return bool(value) and cf.CFBooleanGetValue(value)

        def nudge_until(check, seconds):
            # a hidden app is slow to update, and selecting the box again wakes it up
            deadline = time.time() + seconds
            while not check():
                if time.time() > deadline:
                    return False
                select()
                time.sleep(0.1)
            return True

        if action == "select":
            return select()

        # type: check each step before the next, or letters can get lost
        for attempt in range(3):
            nudge_until(selected, 1)
            empty = cf.CFStringCreateWithCString(None, b"", UTF8)
            borrowed.append(empty)
            ax.AXUIElementSetAttributeValue(element, NAMES["AXValue"], empty)
            nudge_until(lambda: text(element, "AXValue") == "", 1)
            # emojis are two halves inside, and Spotify only accepts them one half at a time
            halves = words.encode("utf-16-le")
            for i in range(0, len(halves), 2):
                send_key(int(found[0]), halves[i:i + 2].decode("utf-16-le", "surrogatepass"))
            if nudge_until(lambda: text(element, "AXValue") == words, 1.5):
                send_key(int(found[0]), "\r", RETURN)
                return True
        return False
    finally:
        for value in borrowed:
            cf.CFRelease(value)
        cf.CFRelease(app)


def press(app_name, item):
    """Press a button or link that read_app found."""
    return read_app(app_name, item, "press")


def row_count(app_name, table):
    """How many rows a list really has, counting its header and the rows that aren't loaded. 0 if it doesn't say."""
    return int(read_app(app_name, table, "count"))


def select(app_name, item):
    """Click into a text box that read_app found."""
    return read_app(app_name, item, "select")


def type_into(app_name, item, words):
    """Put words into a text box that read_app found, then press Return."""
    return read_app(app_name, item, "type", words)


def everything(items):
    """Walk the tree from top to bottom, one item at a time."""
    for item in items:
        yield item
        yield from everything(item["children"])
