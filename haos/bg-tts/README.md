# BG TTS (Bulgarian voice)

Local Bulgarian text-to-speech for Home Assistant over the **Wyoming protocol**, powered by
[monydochev/bgmtts2](https://huggingface.co/monydochev/bgmtts2) and
[monydochev/bgmtts](https://huggingface.co/monydochev/bgmtts) — CPU only, no cloud, **MIT** licensed.

**7 voices** are exposed to Home Assistant:

| Voice | Глас | Model | Character |
|---|---|---|---|
| `woman` | Жена | bgmtts2 | first female voice, neutral |
| `man` | Мъж | bgmtts2 | first male voice |
| `woman2` | Жена 2 | bgmtts2 | warmer and calmer |
| `man2` | Мъж 2 | bgmtts2 | lower and softer |
| `woman3` | Жена 3 | bgmtts2 | clear and lively — good for announcements |
| `classic-woman` | Класическа жена | bgmtts | the original bgmtts voice |
| `classic-man` | Класически мъж | bgmtts | the original bgmtts voice |

bgmtts2 also reads **direct speech** („— Бързо! — извика тя.“) as a character's line and lets you
**switch voice inside one text** with tags: `[жена]`, `[мъж]`, `[жена2]`, `[мъж2]`, `[жена3]`.

Numbers, dates, times, money and abbreviations are read out correctly; English words are
pronounced with a Bulgarian accent.

## After starting the add-on

1. The models are inside the image Home Assistant pulled, so the log shows
   `Using the model files built into the image` and then `bgmtts2 ready` / `bgmtts ready`
   after a second or two — no download on first start.
   (Only a hand-built image without models falls back to downloading them into `/data`.)
2. Add the **Wyoming Protocol** integration pointing at this host on port **10300**.
3. Select **bgmtts** as the text-to-speech engine in **Settings → Voice assistants**,
   or call `tts.speak` with entity `tts.bgmtts` and `voice: woman` (or `man`, `woman2`, `man2`,
   `woman3`, `classic-woman`, `classic-man`).

## Configuration

| Option | Default | Meaning |
|---|---|---|
| `voice` | `woman` | Default voice if the client requests none |
| `model` | `both` | `both` (7 voices), `bgmtts2` (5 voices) or `bgmtts` (2 classic voices) |
| `model_size` | `full` | bgmtts2 copy: `full` = 45 MB, `small` = 15 MB (nearly the same sound, less RAM) |
| `speed` | `1.0` | Speech rate (0.5–2.0) |
| `threads` | auto | onnxruntime threads |
| `debug` | `false` | Verbose logging |

Both models loaded together use roughly 250 MB RAM — set `model: bgmtts2` if you do not need the
two classic voices, and `model_size: small` to use less memory.

Stress marks are always predicted automatically by the 18 MB stress model that both models ship —
there is only one, so there is no option for it. Rare words can still be marked by hand:
`муз+ика` or `му́зика`. Since bgmtts2 0.4.8 a hand-placed mark always wins (also over the rules
that look at the neighbouring words), a word may carry marks on several vowels (`дво̀ета̀жен`), and
`U+0331` right after a word makes it read with no stress at all (`според̱`, not shown in text output).
Since 0.4.9 a marked word is also protected from the abbreviation rules: `кро́ул.` is not read
„кроулица“ and `анана́с. Тя` is not read „ананасело“, while abbreviations on their own
(`ул. Раковски`, `с. Лозен`) are still expanded as before.

Model licenses: **MIT** (free for any use, including commercial).
