# ODIN

Observant Digital Intelligence Network

An AI assistant that talks to you first.

Every assistant I've used waits for me to say something. I wanted one that notices things on its own, like a meeting I'm about to be late for or an email I said I'd answer, and tells me at a moment that actually makes sense. Not while I'm on a call, and not in the middle of something I'm focused on.

I'm building it from scratch (no LangChain, no agent frameworks) because I want to understand every piece of it. I'm keeping a research guide with the papers and articles behind each part, and I'll make it public once the first phase is done.

**Status:** in development, not ready to try yet. Setup instructions will come with the first working version.

## The idea

ODIN watches whatever you give it access to: your calendar, email, messages, your screen, even a video you're watching. When something comes up, it asks two questions before saying anything:

1. Is this worth saying?
2. Is now a good time?

If the answer to both is yes, it speaks. If it's not urgent, it waits for a natural break, like right after a meeting ends. And if you ask "why did you tell me that?", it can show you exactly what triggered it.

Things I want it to be able to do:

- remind me about things before they slip (meetings, deadlines, promises I made in emails)
- stay quiet when I'm on a call or focused, and catch me after
- learn from "not now" so it bugs me less about stuff I don't care about
- push back a little ("you have three meetings back to back and no lunch, want me to move one?")
- play music on Spotify, open tabs, hang up calls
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

## How it works (planned)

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

Right now only the agent part exists (`odin/agent/`): it talks to the model and remembers the conversation. Tools come next, then memory, then the proactive part.

## Model

ODIN runs on [Qwen3 4B Instruct](https://ollama.com/library/qwen3) through [Ollama](https://ollama.com). It's free and runs entirely on my laptop, which matters since ODIN will be reading my calendar and messages. I picked it because it fits on an 8 GB Mac, it's fast, and it's one of the better small models at tool calling. If you have more RAM you can swap in something bigger by changing `MODEL` in `odin/agent/llm.py`.

## Follow along

Star or watch the repo if you want updates. Ideas and feedback are welcome in the issues.
