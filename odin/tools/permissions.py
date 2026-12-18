import ctypes  # lets Python call code built into macOS

# the two Mac libraries we need: one for permissions, one for passing it settings
ax = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")

# tell Python what types these functions take and give back
ax.AXIsProcessTrustedWithOptions.argtypes = [ctypes.c_void_p]
ax.AXIsProcessTrustedWithOptions.restype = ctypes.c_bool
cf.CFDictionaryCreate.argtypes = [ctypes.c_void_p] * 3 + [ctypes.c_long] + [ctypes.c_void_p] * 2
cf.CFDictionaryCreate.restype = ctypes.c_void_p
cf.CFRelease.argtypes = [ctypes.c_void_p]


def ask_for_accessibility():
    """True if ODIN may read and click other apps. If not, macOS shows its popup."""
    # this setting means: "if permission is off, show the popup"
    key = ctypes.c_void_p.in_dll(ax, "kAXTrustedCheckOptionPrompt")
    yes = ctypes.c_void_p.in_dll(cf, "kCFBooleanTrue")
    options = cf.CFDictionaryCreate(
        None, ctypes.byref(key), ctypes.byref(yes), 1,
        ctypes.addressof(ctypes.c_char.in_dll(cf, "kCFTypeDictionaryKeyCallBacks")),
        ctypes.addressof(ctypes.c_char.in_dll(cf, "kCFTypeDictionaryValueCallBacks")),
    )
    allowed = ax.AXIsProcessTrustedWithOptions(options)
    cf.CFRelease(options)
    return allowed


if __name__ == "__main__":
    print("Accessibility allowed:", ask_for_accessibility())
