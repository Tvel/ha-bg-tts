# BG TTS (Bulgarian voice)

Local Bulgarian text-to-speech for Home Assistant over the **Wyoming protocol**,
powered by [monydochev/bgmtts](https://huggingface.co/monydochev/bgmtts) (CPU only, no cloud).

Two voices are exposed to Home Assistant: **Жена / Woman** and **Мъж / Man**.
Numbers, dates, times, money and abbreviations are read out correctly; English words are
pronounced with a Bulgarian accent.

## After starting the add-on

1. First start downloads the model files (≈12 MB + stress model up to 238 MB) — wait until
   the log shows `bgmtts ready`.
2. Add the **Wyoming Protocol** integration pointing at this host on port **10300**.
3. Select **bgmtts** as the text-to-speech engine in **Settings → Voice assistants**,
   or call `tts.speak` with entity `tts.bgmtts` and `voice: woman` / `voice: man`.

## Configuration

| Option | Default | Meaning |
|---|---|---|
| `voice` | `woman` | Default voice if the client requests none |
| `stress` | `large` | Stress model: `none`, `small`, `base`, `large` |
| `speed` | `1.0` | Speech rate (0.5–2.0) |
| `threads` | auto | onnxruntime threads |
| `debug` | `false` | Verbose logging |

Model license: **MIT** (free for any use, including commercial).
