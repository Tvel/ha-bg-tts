# BG TTS (Bulgarian voice)

Local Bulgarian text-to-speech for Home Assistant over the **Wyoming protocol**, powered by
[monydochev/bgmtts3](https://huggingface.co/monydochev/bgmtts3),
[monydochev/bgmtts2](https://huggingface.co/monydochev/bgmtts2) and
[monydochev/bgmtts](https://huggingface.co/monydochev/bgmtts) — CPU only, no cloud, **MIT** licensed.

**Up to 13 voices** are exposed to Home Assistant:

| Voice | Глас | Model | Character |
|---|---|---|---|
| `woman` | Жена | bgmtts2 | first female voice, neutral |
| `man` | Мъж | bgmtts2 | first male voice |
| `woman2` | Жена 2 | bgmtts2 | warmer and calmer |
| `man2` | Мъж 2 | bgmtts2 | lower and softer |
| `woman3` | Жена 3 | bgmtts2 | clear and lively — good for announcements |
| `man3` | Мъж 3 | bgmtts3 | new third male voice, English with English sounds |
| `bgmtts3-woman` … `bgmtts3-woman3` | (bgmtts3) | bgmtts3 | the bgmtts3 copies of the five voices above |
| `classic-woman` | Класическа жена | bgmtts | the original bgmtts voice |
| `classic-man` | Класически мъж | bgmtts | the original bgmtts voice |

bgmtts2 and bgmtts3 also read **direct speech** („— Бързо! — извика тя.“) as a character's line
and let you **switch voice inside one text** with tags: `[жена]`, `[мъж]`, `[жена2]`, `[мъж2]`,
`[жена3]`, `[мъж3]`.

Numbers, dates, times, money and abbreviations are read out correctly. **English words and
sentences get English pronunciation on the bgmtts3 voices** (`man3`, `bgmtts3-*`) — the add-on
image ships `espeak-ng` for it; the older models read English with a Bulgarian accent.

## After starting the add-on

1. The models are inside the image Home Assistant pulled, so the log shows
   `Using the model files built into the image` and then `bgmtts ready`, `bgmtts2 ready` and
   `bgmtts3 ready` after a second or two — no download on first start.
   (Only a hand-built image without models falls back to downloading them into `/data`.)
2. Add the **Wyoming Protocol** integration pointing at this host on port **10300**.
3. Select **bgmtts** as the text-to-speech engine in **Settings → Voice assistants**,
   or call `tts.speak` with entity `tts.bgmtts` and `voice: woman` (or `man`, `woman2`, `man2`,
   `woman3`, `man3`, `bgmtts3-woman` … `bgmtts3-woman3`, `classic-woman`, `classic-man`).

## Configuration

| Option | Default | Meaning |
|---|---|---|
| `voice` | `woman` | Default voice if the client requests none |
| `model` | `all` | `all` (13 voices), `both` (7: bgmtts2 + bgmtts), `bgmtts3` (6 voices), `bgmtts2` (5) or `bgmtts` (2 classic) |
| `model_size` | `full` | bgmtts2/bgmtts3 copy: `full` = 45 MB / 52 MB, `small` = 15 MB / 18 MB (nearly the same sound, less RAM) |
| `speed` | `1.0` | Speech rate (0.5–2.0) |
| `threads` | auto | onnxruntime threads |
| `debug` | `false` | Verbose logging |

All three models loaded together (`model: all`) use roughly 350 MB RAM — with `model: both` it is
about 250 MB; pick a single `model` if that is too much, and `model_size: small` uses less memory.

Stress marks are always predicted automatically by the 18 MB stress model that all three models
ship — there is only one, so there is no option for it. Rare words can still be marked by hand:
`муз+ика` or `му́зика`. Since bgmtts2 0.4.8 a hand-placed mark always wins (also over the rules
that look at the neighbouring words), a word may carry marks on several vowels (`дво̀ета̀жен`), and
`U+0331` right after a word makes it read with no stress at all (`според̱`, not shown in text output).
Since 0.4.9 a marked word is also protected from the abbreviation rules: `кро́ул.` is not read
„кроулица“ and `анана́с. Тя` is not read „ананасело“, while abbreviations on their own
(`ул. Раковски`, `с. Лозен`) are still expanded as before.

Model licenses: **MIT** (free for any use, including commercial). bgmtts3's English pronunciation
uses the separate `espeak-ng` program (GPL-3), installed as a distro package in the image.
