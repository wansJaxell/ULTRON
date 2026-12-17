# ULTRON — a local, voice-first personal AI agent

**English** · [Türkçe](README.tr.md)

ULTRON runs on your own computer. Say "ULTRON", tell it what you need, and it **actually does the work** — writes files, runs commands (after asking you), searches the web, researches topics, takes notes, generates images — while showing every real action on a holographic HUD. It speaks with a robotic voice and lives on screen as a glowing red orb.

The brain is [OpenClaw](https://openclaw.ai) with a **local model** (Ollama, `qwen3.5:9b` by default). When the local model struggles, ULTRON can hand a task to a free cloud model (NVIDIA) — **but only if you say so**.

![ULTRON HUD, idle and waiting for its wake word](docs/media/ultron-idle.png)

*Idle state: live CPU/RAM/GPU telemetry, the activity panel (OPERATIONS) waiting, status bar "asleep — say ULTRON". The UI text is Turkish; the project is Turkish-first.*

---

## Demo

**Live web search** (real time): "Can you check the weather for London?" → ULTRON searches (see `aradı London weather today` in the OPERATIONS panel) and answers by voice.

![ULTRON searching the web in real time](docs/media/ultron-web-search.webp)

**Honesty check and helper** (2× speed): the local model replies without doing any work → the panel shows **İŞLEM YOK** (NO ACTION) → ULTRON says "I'm struggling with this, shall I give it to the helper?" → the helper writes the answer into today's folder (`yazdı … YRD`).

![ULTRON flagging a claim without action and handing the task to the helper](docs/media/ultron-helper.webp)

**Full demo (11 min, with ULTRON's voice, Turkish and English):** [ultron-demo.mp4](https://github.com/wansJaxell/ULTRON/releases/download/v0.1.0/ultron-demo.mp4)

### About the pauses in the video

You will notice ULTRON pausing for several seconds — sometimes much longer — before it answers, and the orb stuttering at times. That is not the design; it is the hardware and the model it ran on:

- **The local model:** `qwen3.5:9b` with a 32k context nearly fills an 8 GB GPU, so part of it runs on the CPU. The first reply after a pause also includes loading the model.
- **The machine:** a laptop with an RTX 4060 (8 GB) and 16 GB RAM, which at the same time runs GPU speech recognition, the 3D HUD in the browser, text-to-speech and, during recording, the screen recorder. RAM was often below 1 GB free.
- **The cloud helper:** NVIDIA's free tier answers in seconds at some hours and not at all at others; ULTRON waits up to 45 s per model before trying the next.

ULTRON is a system that has to be **tuned to the device it runs on — or the device has to be sized for the system**. On this laptop the fixes are either lighter settings (a smaller context, a smaller speech model, a lighter HUD) or more memory (32 GB+ RAM lets a much faster 30B mixture-of-experts model run locally). See [Status and limits](#status-and-limits).

---

## Why

Small local models are good at talking and bad at doing. Left alone, a 9B model will happily say "I'm creating the config file… 75% done" without ever calling a tool. ULTRON is built around that problem:

- **Hear well** — GPU speech recognition, a custom vocabulary, noise and hallucination filtering.
- **Do, don't narrate** — every turn is checked: a claim of work with no tool call behind it is flagged on screen as **NO ACTION** and retried once.
- **Show everything** — every tool call appears on the HUD, with who did it (local or helper).
- **Ask before acting** — shell commands, form input, downloads and every desktop click require a spoken "yes".
- **Do the critical parts in code** — notes, vault search, research and image generation are driven by code, not left to the model's judgement.

---

## How you talk to it

| You say | ULTRON |
|---|---|
| "**ULTRON**" | Wakes up. Before that it ignores all speech. |
| Describe the task; pauses are fine | Collects everything into one message and shows it live. |
| Stop talking for **3 s** (or say "**HADİ**" — "go") | Starts working and stops listening for commands. |
| (talking, coughing, TV while it works) | Ignored — the work is not interrupted. |
| "**ULTRON dur**" ("stop") | Stops the current task. |
| "…, **bitince haber ver**" ("tell me when done") | Runs the task **in the background** (max. 2); announces the result by itself later. |
| "… **araştır**" ("research …") | Multi-source research in the background; writes a cited report and reads you a summary. |
| "**Şunu not al**: …" ("note this: …") | Writes the note into an Obsidian-compatible vault (by code, not by the model). |
| "**Kasada** X ne var?" ("what's in the vault about X?") | Searches the vault and answers from the notes it found. |
| "… **çiz**" ("draw …") | Generates an image with ComfyUI (Flux schnell) in the background. |
| "**Yardımcını çalıştır**" ("use your helper") | Hands the last task to the cloud helper model. |
| "Evet" / "Hayır" ("yes" / "no") | Answers "Shall I give this to the helper?" or "Shall I run this command?". |

After a reply ULTRON keeps listening for 30 s without the wake word, then goes back to sleep.

---

## How it works

### Architecture

```mermaid
flowchart TB
    subgraph Browser["Browser — 127.0.0.1:8765"]
        MIC["Microphone<br/>AudioWorklet + anti-alias filter"]
        HUD["Orb + HUD<br/>activity panel, telemetry"]
    end

    subgraph Voice["Python voice server"]
        VAD["Voice activity detection<br/>Silero VAD + 320 ms pre-roll"]
        STT["Speech-to-text<br/>faster-whisper large-v3-turbo (GPU)<br/>CPU fallback: small"]
        SES["Session state machine<br/>sleep · dictate · work · confirm · approve"]
        CODE["Code-driven skills<br/>notes · vault search · research · images"]
        TTS["Robotic voice<br/>Edge TTS + ffmpeg effects"]
    end

    subgraph OC["OpenClaw gateway — 127.0.0.1:18789"]
        LOCAL["Local agent<br/>Ollama qwen3.5:9b"]
        HELPER["Helper agent<br/>NVIDIA free tier, only with consent"]
        GATE["ultron-onay plugin<br/>spoken approval gate"]
        TOOLS["Tools<br/>files · exec · web search · browser · desktop"]
    end

    COMFY["ComfyUI<br/>Flux schnell"]
    SEARX["SearXNG<br/>local web search"]

    MIC -- "16 kHz PCM over WebSocket" --> VAD --> STT --> SES
    SES -- "chat.send / abort / approvals<br/>(WebSocket v4)" --> LOCAL
    SES -. "only after 'yes'" .-> HELPER
    LOCAL --> GATE --> TOOLS
    HELPER --> GATE
    TOOLS -- "tool events" --> SES
    SES --> CODE
    CODE --> COMFY
    TOOLS --> SEARX
    SES --> TTS -- "audio + activity lines" --> HUD
```

### Conversation states

```mermaid
stateDiagram-v2
    [*] --> Sleep
    Sleep --> Dictate: "ULTRON"
    Dictate --> Dictate: more speech (collected)
    Dictate --> Sleep: "iptal" (cancel) / 30 s with nothing said
    Dictate --> Work: 3 s silence or "HADİ"
    Work --> Approve: agent wants to run a command / click / type
    Approve --> Work: "evet" (allow once)
    Approve --> Work: "hayır" or 30 s silence (deny)
    Work --> Confirm: local model struggles or claimed work without tools
    Confirm --> Work: "evet" → helper takes the task
    Confirm --> Dictate: "hayır"
    Work --> Dictate: done → spoken report
    Work --> Dictate: "ULTRON dur" (stop)
```

### One task, end to end

```mermaid
sequenceDiagram
    actor P as You
    participant U as ULTRON
    participant A as Local agent (OpenClaw)
    participant G as Approval gate

    P->>U: "ULTRON, create a bot folder with config.json and bot.py, then run it"
    Note over U: 3 s silence → work mode
    U->>A: task + folder context (chat.send)
    A-->>U: tool: write bot/config.json
    U-->>P: HUD: ✎ wrote bot/config.json
    A-->>U: tool: write bot/bot.py
    A->>G: exec "python bot.py"
    G-->>U: approval requested
    U->>P: "Shall I run this command? python bot.py"
    P->>U: "Evet"
    U->>G: allow once
    A-->>U: tool result + final text
    Note over U: honesty check: claims vs. tool calls
    U->>P: spoken report: "Done, the bot printed BTCUSDT."
```

### Safety gates

```mermaid
flowchart TD
    T["Agent picks a tool"] --> Q{"Which tool?"}
    Q -- "file write / edit" --> F{"Inside the work folder?"}
    F -- yes --> OK["Runs"]
    F -- no --> NO["Refused"]
    Q -- "shell command" --> V["ULTRON asks out loud"]
    Q -- "browser: type, fill, select, script, download" --> V
    Q -- "desktop: click, type, key, open/close app" --> W{"Target is ULTRON or OpenClaw?"}
    W -- yes --> NO
    W -- no --> V
    Q -- "browser: open, read, click / desktop: screenshot, list windows" --> OK
    V -- "short 'evet'" --> OK
    V -- "'hayır' / 30 s silence" --> NO
```

- **Cloud helper consent:** nothing goes to the cloud unless you said "use your helper" or answered "yes" to ULTRON's question. Only the task text is sent — never the conversation or your notes.
- **Background job announcements** wait until ULTRON is silent, you are not speaking, nothing is being dictated and 1.5 s have passed.
- **Image generation** never touches the GPU while your video jobs run: it waits, then unloads the local LLM, generates, and frees ComfyUI's models afterwards.

---

## Features

- **Hearing:** `large-v3-turbo` on the GPU (measured on far-field speech: word error rate 38 % → 10 %, 2 s → 0.3 s, 1.1 GB VRAM, no slowdown of the local LLM). Falls back to CPU `small` automatically. Add your own names and terms to `voice/sozluk.txt`.
- **Activity panel:** every tool call with time, target and actor (LOCAL / HELPER).
- **Honesty check:** "I'm doing it / I did it" with no tool call → **NO ACTION** on screen, one retry, then ULTRON offers the helper.
- **Background jobs + proactive speech:** long tasks run in their own sessions; ULTRON speaks up when they finish, or when a long-busy GPU frees up.
- **Deep research:** OpenClaw's `deep-research` plugin collects sources; if it produces no findings, ULTRON has the helper summarize the collected quotes with citations. Reports go to `ULTRON-isleri/arastirmalar/`.
- **Notes vault:** Obsidian-compatible (`ULTRON-isleri/kasa/`, OpenClaw `memory-wiki`). Research reports are added too.
- **Images:** ComfyUI with Flux schnell (GGUF Q4, 4 steps, 1024²). Turkish request → English prompt → image saved under `ULTRON-isleri/gorseller/<date>/`.
- **Browser and desktop (experimental):** a separate, signed-out Chrome profile, and mouse/keyboard control via `cua-computer`. Every risky action goes through the spoken approval gate. A 9B local model cannot yet use these reliably for multi-step tasks.
- **Projects as memory:** each project lives in its own folder in the work folder; everyday tasks go to a dated `gunluk/` folder that is cleaned after a week.
- **Barge-in and speaker use:** interrupt ULTRON while it talks; layered echo suppression means no headset is needed.
- **Robotic voice:** Edge TTS (`tr-TR-AhmetNeural`) + an ffmpeg effect chain (`voice/ses_ayari.json`).

---

## Requirements

- Windows 10/11 (Linux/macOS are expected to work but untested)
- Python 3.10+, [ffmpeg](https://ffmpeg.org) on PATH, Chrome or Edge
- [OpenClaw](https://openclaw.ai) 2026.12.11+ and [Ollama](https://ollama.com) with a model (e.g. `qwen3.5:9b`)
- Optional: an NVIDIA GPU (8 GB is enough together with the local model)
- Optional: a free [NVIDIA API key](https://build.nvidia.com) for the helper
- Optional: [ComfyUI](https://github.com/comfyanonymous/ComfyUI) with Flux schnell GGUF models, [SearXNG](https://github.com/searxng/searxng) for local web search
- Internet: for text-to-speech (Edge TTS) and, if you use them, the helper and web search

Tested on: i7-13650HX, RTX 4060 Laptop 8 GB, 16 GB RAM. 16 GB RAM is tight when the browser, ComfyUI and video work run at the same time.

## Installation

```powershell
git clone https://github.com/wansJaxell/ULTRON.git
cd ULTRON
python -m pip install -r voice/requirements.txt
python -m pip install -r voice/requirements-gpu.txt   # optional: GPU speech recognition
python -c "from faster_whisper.utils import download_model; download_model('large-v3-turbo'); download_model('small')"
Copy-Item workspace\*.md $env:USERPROFILE\.openclaw\workspace\   # persona; fill in USER.md
openclaw plugins install .\openclaw-eklenti\ultron-onay --link   # spoken approval gate
```

### Settings

Defaults live in `voice/ultron_ayar.json`. Put machine-specific values in `voice/ultron_ayar.yerel.json` (git-ignored):

```json
{
  "calisma_klasoru": "~/Desktop/Projects/ULTRON-isleri",
  "sessizlik_sn": 3,
  "dinleme_sn": 30
}
```

`sessizlik_sn` is the silence that starts a task after you have spoken; `dinleme_sn` is how long ULTRON stays awake (and waits for yes/no) when nothing is said.

### Helper (optional)

Set `NVIDIA_API_KEY` and add a provider to `~/.openclaw/openclaw.json` that is only used when explicitly requested:

```json5
{
  models: {
    providers: {
      "nvidia-yardimci": {
        baseUrl: "https://integrate.api.nvidia.com/v1",
        api: "openai-completions",
        apiKey: "NVIDIA_API_KEY",
        timeoutSeconds: 300,
        models: [
          { id: "qwen/qwen4-35b-a3b", name: "Helper (Qwen4 35B)", input: ["text"] },
          { id: "nvidia/nemotron-3-ultra-550b-a55b", name: "Helper (Nemotron 3 Ultra)", input: ["text"] },
          { id: "nvidia/nemotron-3.5-lightning-30b-a3b", name: "Helper (Nemotron 3.5 Lightning)", input: ["text"] },
        ],
      },
    },
  },
}
```

The order comes from `yardimci_modeller` in `voice/ultron_ayar.json`. Free-tier models are sometimes unavailable; ULTRON waits 45 s, moves to the next one, and remembers the last model that worked. Leave the list empty to disable the helper.

## Usage

Double-click `ULTRON.bat`. When the system is ready, Chrome (or Edge) opens full screen with its own profile. Microphone permission is asked once. Exit full screen with F11, close with Alt+F4.

End-to-end test without a microphone (synthesizes your words and streams them like a mic):

```powershell
python -m voice.e2e_deneme "Ultron, deneme adında bir klasörde not.txt oluştur, içine selam yaz. Hadi."
```

## Project layout

| Path | Purpose |
|---|---|
| `voice/sunucu.py` | Starlette server, browser WebSocket, live telemetry |
| `voice/oturum.py` | Session state machine: sleep → dictate → work → report; helper, approvals, background jobs |
| `voice/komut.py` | Spoken commands: wake word, HADİ, stop, cancel, helper, yes/no, research, notes, images |
| `voice/gecit.py` | OpenClaw gateway client (WebSocket v4): runs, tool events, abort, approvals, helper model order |
| `voice/arka.py` | Background jobs in their own sessions |
| `voice/denetim.py` | Honesty check: claims vs. tool calls, struggle detection |
| `voice/etkinlik.py` | Turns tool calls into activity lines |
| `voice/arastirma.py` | Deep research via the plugin's own API, report file, spoken summary |
| `voice/kasa.py` | Notes vault: write notes, search notes |
| `voice/gorsel.py`, `voice/comfy/` | ComfyUI image generation with GPU queueing |
| `voice/stt.py`, `voice/vad.py` | Speech recognition (GPU → CPU fallback), speech endpointing, echo rules |
| `voice/tts.py`, `voice/efekt.py` | Edge TTS and the robotic effect chain |
| `openclaw-eklenti/ultron-onay/` | OpenClaw plugin: spoken approval for browser and desktop actions |
| `web/` | Page, orb, HUD, mic worklet and resampling filter |
| `workspace/` | ULTRON persona files for the OpenClaw workspace |
| `docs/superpowers/` | Design documents and measurements |

## Tests

```powershell
python -m pytest voice/tests -q          # 346 tests
node --test web/tests openclaw-eklenti   # resampler + approval rules
```

## Security and privacy

- The voice server listens only on `127.0.0.1` and rejects connections from other origins. The OpenClaw token is read only on the server and never sent to the browser.
- Your voice and its transcript never leave your computer. What does leave: the text ULTRON speaks (Edge TTS, Microsoft), search queries (your search engines via SearXNG), and — **only with your consent** — tasks handed to the helper, plus research questions and collected source quotes.
- File tools are confined to the work folder. Shell commands can reach beyond it, which is why every command needs a spoken "yes". A command you approve runs with your user rights.
- The browser uses a separate profile with none of your accounts. ULTRON cannot click its own window or OpenClaw's UI.

## Status and limits

- The local 9B model handles single-step tasks well but often stops early in multi-step browser or desktop work. A stronger local model (e.g. a 30B mixture-of-experts model with 32 GB+ RAM) is the planned next step.
- The NVIDIA free tier varies by time of day.
- Turkish-first: commands, persona and UI text are Turkish. Other languages would need the command parser (`voice/komut.py`) and persona translated.

## Credits

- Orb scene and overlay styles adapted from Sagar Tamang's [ultron-by-sagar-builds](https://github.com/SAGAR-TAMANG/ultron-by-sagar-builds) (MIT).
- [Three.js](https://threejs.org) (MIT), [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [Silero VAD](https://github.com/snakers4/silero-vad), [edge-tts](https://github.com/rany2/edge-tts), [OpenClaw](https://openclaw.ai), [ComfyUI](https://github.com/comfyanonymous/ComfyUI), [SearXNG](https://github.com/searxng/searxng).

## Disclaimer

A fan project, not affiliated with Marvel or Disney. The name "ULTRON" is used only as inspiration.

## License

MIT — see [LICENSE](LICENSE).
