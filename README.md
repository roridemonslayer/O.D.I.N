# ODIN

Observant Digital Intelligence Network

An AI assistant that talks to you first.

Every assistant I've used waits for me to say something. I wanted one that notices things on its own, like a meeting I'm about to be late for or an email I said I'd answer, and tells me at a moment that actually makes sense. Not while I'm on a call, and not in the middle of something I'm focused on.

I'm building it from scratch (no LangChain, no agent frameworks, no Python packages at all) because I want to understand every piece of it.

**Status:** in development. Right now you type to it, and it can chat, control Spotify in the background and open apps. The part where it talks first is what I'm building toward, and it isn't here yet.

## What works today

| You type | ODIN does |
|---|---|
| `play passionfruit by drake` | finds that song on Spotify and plays it |
| `play some deftones` | plays a random song by them |
| `play some deftones from my liked songs` | same, but only songs you've liked |
| `skip`, `pause`, `resume` | controls the music |
| `make a playlist called gym and add this song to it` | makes a private playlist and adds what's playing |
| `remove this song from the gym playlist` | takes it out |
| `delete the gym playlist` | deletes it right away, but only if you get the name exactly right |
| `tell me about this song` | says the album and who wrote and produced it |
| `open calculator and notes` | opens both |
| `what time is it` | checks the clock instead of guessing |
| anything else | talks to you |

Spotify stays in the background the whole time, so you can keep working in another app. It doesn't need a Spotify API key.

## Try it

You need a Mac, Python 3.9 or newer, [Ollama](https://ollama.com), and the Spotify desktop app (signed in) if you want music. I've only tested it on my own M2 MacBook with 8 GB of RAM and Spotify Premium, so if something breaks on yours, please open an issue.

```bash
ollama pull qwen3:4b-instruct
git clone https://github.com/roridemonslayer/O.D.I.N.git
cd O.D.I.N/odin/agent
python3 main.py
```

Ollama has to be running. If it isn't, run `ollama serve` in another terminal tab.

The first time, your Mac will ask for Accessibility access. ODIN uses it to read and press buttons in Spotify. Without it, playing a song by name won't work. Type `bye` to quit.

ODIN calls you Rori, because that's me. You can change the name in `SYSTEM_PROMPT` in `odin/agent/main.py`.

## How it works today

```
you type ─▶ clear command? ── yes ─▶ run the tool ─▶ check it worked ─▶ tell you
                  │                       ▲
                  └─ no ─▶ local model ───┘
                           (picks a tool, or just replies)
```

- **Clear commands skip the model.** "Skip" goes straight to code, so it's quick. Anything less obvious goes to the model.
- **The model picks, the code does.** The model only says which tool it wants. Python runs it.
- **It uses Spotify through macOS Accessibility**, the feature made for screen readers. It gives ODIN a list of what's in the window, like "button: Play", even when the window is hidden.
- **It checks before it answers.** After pressing play, it asks Spotify what's actually playing.

One downside: if Spotify changes its layout or button names, playing songs by name could break until I update it.

## Where it's going

The plan is for ODIN to watch whatever you give it access to: your calendar, email, messages, your screen, even a video you're watching. When something comes up, it'll ask two questions before saying anything:

1. Is this worth saying?
2. Is now a good time?

If the answer to both is yes, it speaks. If it's not urgent, it waits for a natural break, like right after a meeting ends. And if you ask "why did you tell me that?", it can show you exactly what triggered it.

Things I want it to be able to do:

- remind me about things before they slip (meetings, deadlines, promises I made in emails)
- stay quiet when I'm on a call or focused, and catch me after
- learn from "not now" so it bugs me less about stuff I don't care about
- push back a little ("you have three meetings back to back and no lunch, want me to move one?")
- open tabs, hang up calls
- look at my screen or a video I'm watching and answer questions about it
- wake up when I say "Odin", using a wake word model I train on my own voice

## Why this is different

There are already good local voice assistants ([isair/jarvis](https://github.com/isair/jarvis), [JarvisAi](https://github.com/PanPenek/JarvisAi), [voicebot](https://github.com/madcato/voicebot)) and big companies have proactive features (ChatGPT Pulse, Gemini). But I couldn't find one that thinks about *when* to interrupt you, explains itself, and measures how often it gets that wrong. isair/jarvis even lists proactivity as missing on its own roadmap ([#386](https://github.com/isair/jarvis/issues/386)).

So that's the part I care about most. I'm going to build a benchmark: simulated days full of events, each one labeled "should speak" or "should stay quiet," and publish ODIN's precision and recall with every version.

Goals I'm holding myself to:

| | Target |
|---|---|
| Spoke and it mattered (precision) | > 90% |
| Mattered and it spoke (recall) | > 80% |
| Non-urgent interruptions during calls or focus | 0 |
| Time from when I stop talking to when it answers | < 1 s |
| Wake word false triggers | < 1 per hour |

## How talking first will work (planned)

```
 watchers ─▶ events ─▶ scorer ─▶ interruptibility check ─▶ speak now / wait for a break
 (calendar,             (worth        (on a call? typing?          │
  email, github,         saying?)      just finished?)              │
  promises)                                                         ▼
mic → wake word → speech-to-text ─▶ agent (LLM + tools + memory) ─▶ text-to-speech → speaker
                                                  ▲
                                   feedback ("not now", "why?") ──▶ scorer learns
```

The scorer starts simple:

```
worth_saying = urgency × relevance × (1 − annoyance)
```

Memory comes before this, then the proactive part.

## Model

ODIN runs on [Qwen3 4B Instruct](https://ollama.com/library/qwen3) through [Ollama](https://ollama.com). It's free and runs entirely on my laptop, which matters since ODIN will be reading my calendar and messages.

I tried the smaller 1.7B version to make it faster. Over 24 tries (12 messages, twice each), 4B did the right thing 20 times and 1.7B only 9, so I kept 4B even though it's slower. If you have more RAM you can swap in something bigger by changing `MODEL` in `odin/agent/llm.py`.

## Follow along

Star or watch the repo if you want updates. Ideas and feedback are welcome in the issues.
