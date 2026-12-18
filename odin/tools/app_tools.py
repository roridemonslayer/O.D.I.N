import subprocess  # lets Python run terminal commands

from music_tools import open_spotify


def open_app(name):
    if name.strip().lower() == "spotify" and open_spotify():  # opened so ODIN can read its screen
        return "Opened Spotify."
    # same as typing `open -a Spotify` in the terminal
    result = subprocess.run(["open", "-a", name], capture_output=True)
    if result.returncode == 0:  # 0 = success, anything else = failed
        return f"Opened {name}."
    return f"Couldn't find an app called {name}."


OPEN_APP_TOOL = {
    "type": "function",
    "function": {
        "name": "open_app",
        "description": "Open an app on Rori's Mac by name, like Spotify, Safari, or Notes.",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "The app's name, e.g. Spotify"},
            },
            "required": ["name"],
        },
    },
}


if __name__ == "__main__":
    print(open_app("Calculator"))
    print(open_app("NotARealApp"))
