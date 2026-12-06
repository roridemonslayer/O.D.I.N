# ODIN

**O**bservant **D**igital **I**ntelligence **N**etwork

A personal voice assistant that **talks first, at the right moment**.

Most assistants wait for you to speak. ODIN watches over everything you give it access to (your calendar, messages, screen, even the video you're watching), and speaks up when something matters: *"Your 1:1 is in 20 minutes and it's across the building."* It also decides **when** you can be interrupted. It won't cut in while you're on a call or deep in focus, and it can always tell you **why** it spoke.

Built from scratch: no LangChain, no assistant frameworks. Every model it uses is studied and documented in a research guide (papers, articles, and notes) that will become public once the first phase of ODIN is fully done.

> 🚧 In development. Not ready to try yet. 

## At a glance

What ODIN is being built to do:

- 🗣️ **Talks first.** Watches your calendar, email, and projects, and speaks up when something matters.
- ⏱️ **Picks the right moment.** Stays quiet while you're on a call or focused, and saves low-priority news for a natural break.
- 🤝 **Keeps your promises.** Catches "I'll send it by Friday" in what you write and reminds you before the deadline.
- ❓ **Explains itself.** Ask "why did you tell me that?" and it shows exactly what triggered it.
- 📉 **Learns when to speak and when not to.** "Not now" and ignored messages tune it over time.
- 📊 **Measured.** Publishes how often it speaks when it shouldn't (precision/recall).
- 🔒 **Free and local.** Runs on your own Mac with open models. No cloud, no API costs.
- 🛠️ **From scratch.** No LangChain or agent frameworks.

## What ODIN will be able to do

The goal is one assistant that sees what you see and handles the busywork:

- 🎬 **Watch with you.** Look at the video you're watching and answer questions about it or summarize it.
- 📞 **Handle calls.** Hang up or decline a call for you, and stay responsive while you're on the phone.
- 🎵 **Control your music.** Play, pause, and queue songs on Spotify.
- 🌐 **Run your browser.** Open tabs, find pages, and pull up what you need.
- 📅 **Know your day.** Read your calendar, email, and messages, and remind you before things slip.
- 🖥️ **Read your screen.** Understand what's in front of you and help with it.

You choose what ODIN can access. Everything runs locally, so your data stays on your machine.

## Model

ODIN runs on **[Qwen3 4B Instruct](https://ollama.com/library/qwen3)** through [Ollama](https://ollama.com): free, open-weight, and fully local.

Why this model:
- **Runs on an 8 GB laptop.** A quantized 4B model uses about 2.5 GB of memory, so it fits beside the rest of the system.
- **Good at tool calling.** The agent loop depends on the model picking the right tool and returning valid JSON.
- **Fast enough for voice.** Small models start replying quickly, which helps reach the < 1 s response target.

Have more RAM? You can swap in a bigger model (for example `qwen3:8b`) by changing `MODEL` in `odin/agent/llm.py`.

---

## Prior work, and where ODIN fits

| Project | What it does well | What it doesn't do |
|---|---|---|
| [isair/jarvis](https://github.com/isair/jarvis) (2k★) | Local voice, joins room conversations, knowledge-graph memory, MCP tools, published evals | Proactivity is marked ❌ Missing in its own roadmap ([#386](https://github.com/isair/jarvis/issues/386)); meetings need a manual "Pause Listening" |
| [PanPenek/JarvisAi](https://github.com/PanPenek/JarvisAi) | Wake word, 31 tools, screen vision, memory | Waits for you to speak |
| [madcato/voicebot](https://github.com/madcato/voicebot) | Barge-in, ambient mode, proactive suggestions from screen captures | No interruption timing, no measured false-alarm rate |
| ChatGPT Pulse | Proactive daily briefing | Text cards once a day, cloud only, not real time, not voice |
| Gemini proactive assistant | Surfaces info before you ask | Cloud only, closed, no control over when it interrupts |

Local voice assistants with memory, tools, and wake words already exist. Proactive assistants from big companies already exist. **What's missing is an assistant that reasons about _when_ to interrupt you, explains why, learns from your feedback, and publishes how often it gets it wrong.** That's ODIN.

---

## What makes it different

### 1. It talks first ⭐
**Watchers** (calendar, email, GitHub, and so on) emit events. A **scorer** decides whether each event is worth saying out loud:

```
worth_saying = urgency × relevance × (1 − annoyance)
```

### 2. It picks the right moment ⭐
Deciding *whether* to speak isn't enough. ODIN also decides *when*. It checks **interruptibility signals** before speaking:
- Are you on a call? (Mic or camera in use, Zoom or Meet in front.) → wait
- Are you typing fast or in a focus app? → wait, unless it's urgent
- Did you just finish something? (Meeting ended, long pause in typing.) → good moment

Low-priority messages queue up and get delivered together at the next natural break.

### 3. It catches your promises
ODIN reads what you wrote (sent emails, notes) for commitments like *"I'll email you Sunday"* or *"I'll send it by Friday"* and reminds you before the deadline passes. You make promises and ODIN keeps track of them.

### 4. "Why did you tell me that?"
Every proactive message keeps a reason trace: which watcher fired, the score, and the interruptibility check. Ask "why?" and ODIN tells you exactly why it spoke.

### 5. It learns when to speak and when not to
"Not now," "don't tell me about that again," and ignored messages all get logged. The threshold and timing adjust per topic.

### 6. Pushback
*"You have three events back to back with no lunch. Want me to move one?"* It warns you, then does what you decide.

### 7. Published false-alarm rate
ODIN ships with a **proactive benchmark**: simulated days of events, each labeled "should speak" or "should stay quiet." Every release reports precision and recall. As far as I can find, no open assistant publishes this.

| Metric | Target |
|---|---|
| Proactive precision (spoke and it mattered) | > 90% |
| Proactive recall (mattered and it spoke) | > 80% |
| Interruptions during calls/focus | 0 non-urgent |
| End of speech → first spoken word | < 1 s |
| Wake word false triggers | < 1 per hour |

### 8. Wake word I trained
A small model trained on my own recordings, not a downloaded "Hey Jarvis."

### 9. Memory you can see
Facts about you live in plain records you can read, edit, and delete.

### 10. Everything else a complete assistant does
ODIN also covers what the best local assistants do: it joins conversations in the room ("Odin, what do you think?"), keeps knowledge-graph memory and a daily diary, removes sensitive info before saving, uses web/screen/file/MCP tools, does dictation, has a text chat window and a task queue, and comes as a desktop app. All of it is reimplemented from scratch.

---

## How it works

```
 watchers ─▶ events ─▶ scorer ─▶ interruptibility check ─▶ speak now / queue for next break
 (calendar,             (worth        (on a call? typing?          │
  email, github,         saying?)      just finished?)              │
  promises)                                                         ▼
mic → wake word → speech-to-text ─▶ agent (LLM + tools + memory) ─▶ text-to-speech → speaker
                                                  ▲
                                   feedback log ("not now", "why?") ──▶ scorer learns
```

The planned architecture. Only `odin/agent/` exists so far; the rest gets built phase by phase.

| Part | Folder | Job |
|---|---|---|
| Agent loop | `odin/agent/` | Model picks a tool → run it → feed result back → repeat |
| Tools | `odin/tools/` | Plain Python functions: open apps, music, calendar, email |
| Memory | `odin/memory/` | Facts about you (SQLite, embeddings later) |
| Watchers | `odin/watchers/` | Poll a source, emit events |
| Promises | `odin/watchers/promises.py` | Find commitments in what you wrote |
| Scorer | `odin/proactive/scorer.py` | Is this worth saying? |
| Interruptibility | `odin/proactive/moment.py` | Is now a good time? |
| Reason traces | `odin/proactive/trace.py` | Why it spoke |
| Feedback | `odin/proactive/feedback.py` | Learn from "not now" |
| Audio | `odin/audio/` | Wake word, speech-to-text, text-to-speech |
| Benchmarks | `bench/` | Proactive precision/recall, latency, wake word false triggers |

---

## Status

🚧 **ODIN is still in development and not ready to try yet.** Setup instructions will be added once the first version is ready.

Want to follow along? Star or watch the repo to see updates as ODIN learns to talk first. Ideas and feedback are welcome in the issues.
