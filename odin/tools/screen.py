import ctypes  # lets Python call code built into macOS
import subprocess

# This file looks at apps and presses things in them. It uses Accessibility, the system screen readers use,
# which describes a window as a tree: window > group > row > button...

ax = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
PTR = ctypes.c_void_p
UTF8 = 0x08000100

# tell Python what each Mac function gives back and takes in
for lib, name, gives, takes in [
    (ax, "AXUIElementCreateApplication", PTR, [ctypes.c_int]),
    (ax, "AXUIElementCopyAttributeValue", ctypes.c_int, [PTR, PTR, ctypes.POINTER(PTR)]),
    (ax, "AXUIElementPerformAction", ctypes.c_int, [PTR, PTR]),
    (ax, "AXUIElementSetMessagingTimeout", ctypes.c_int, [PTR, ctypes.c_float]),
    (cf, "CFStringCreateWithCString", PTR, [PTR, ctypes.c_char_p, ctypes.c_uint32]),
    (cf, "CFStringGetCString", ctypes.c_bool, [PTR, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]),
    (cf, "CFURLGetString", PTR, [PTR]),
    (cf, "CFGetTypeID", ctypes.c_ulong, [PTR]),
    (cf, "CFStringGetTypeID", ctypes.c_ulong, []),
    (cf, "CFURLGetTypeID", ctypes.c_ulong, []),
    (cf, "CFArrayGetTypeID", ctypes.c_ulong, []),
    (cf, "CFArrayGetCount", ctypes.c_long, [PTR]),
    (cf, "CFArrayGetValueAtIndex", PTR, [PTR, ctypes.c_long]),
    (cf, "CFRelease", None, [PTR]),
]:
    function = getattr(lib, name)
    function.restype, function.argtypes = gives, takes

NAMES = {
    n: cf.CFStringCreateWithCString(None, n.encode(), UTF8)
    for n in ("AXRole", "AXDescription", "AXTitle", "AXValue", "AXURL", "AXChildren", "AXWindows", "AXPress")
}


def read_app(app_name, press=None):
    """Everything on an app's screen, as nested dicts. Empty list if it can't be read.

    With press=item, it presses that item instead and returns True if it worked.
    """
    found = subprocess.run(["pgrep", "-x", app_name], capture_output=True, text=True).stdout.split()
    if not found:
        return False if press else []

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

    def name_of(element):
        return text(element, "AXDescription") or text(element, "AXTitle") or text(element, "AXValue")

    def read(element, path):
        role = text(element, "AXRole")
        return {
            "role": role,
            "name": name_of(element),
            "path": path,  # directions to this item, e.g. 1st window > 3rd child > 2nd child
            "url": text(element, "AXURL") if role == "AXLink" else "",
            "children": [read(c, path + (i,)) for i, c in enumerate(children(element))] if len(path) < 60 else [],
        }

    app = ax.AXUIElementCreateApplication(int(found[0]))
    ax.AXUIElementSetMessagingTimeout(app, 3)
    try:
        if not press:
            return [read(window, (i,)) for i, window in enumerate(children(app, "AXWindows"))]

        # follow the directions back to the item
        options, element = children(app, "AXWindows"), None
        for step in press["path"]:
            if step >= len(options):
                return False
            element = options[step]
            options = children(element)
        # the page may have changed, so never press unless it's still the same thing
        if not element or (text(element, "AXRole"), name_of(element)) != (press["role"], press["name"]):
            return False
        return ax.AXUIElementPerformAction(element, NAMES["AXPress"]) == 0
    finally:
        for value in borrowed:
            cf.CFRelease(value)
        cf.CFRelease(app)


def press(app_name, item):
    """Press a button or link that read_app found."""
    return read_app(app_name, press=item)


def everything(items):
    """Walk the tree from top to bottom, one item at a time."""
    for item in items:
        yield item
        yield from everything(item["children"])
