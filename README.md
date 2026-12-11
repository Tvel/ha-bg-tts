# BG TTS — Bulgarian voice for Home Assistant

A **Wyoming protocol text-to-speech server** for Home Assistant using the Bulgarian
[bgmtts2](https://huggingface.co/monydochev/bgmtts2) and
[bgmtts](https://huggingface.co/monydochev/bgmtts) models: **7 voices** running fully locally on CPU.

- **Voices:** 5 from bgmtts2 (`woman`, `man`, `woman2`, `man2`, `woman3`) + the 2 original bgmtts
  voices as `classic-woman` / `classic-man` — selectable per Assist pipeline or per `tts.speak` call
- **Expressive reading (bgmtts2):** questions, exclamations and hesitation get natural intonation, and
  **direct speech** (`— Бързо! — извика тя.`) is read as a character's line — good for audiobooks and fairy tales
- **Switch voices inside one text (bgmtts2):** `[жена]`, `[мъж]`, `[жена2]`, `[мъж2]`, `[жена3]` change the
  voice from that point on: `"[мъж2] Вратата се отвори. [жена2] — Бързо! — извика тя."`
- **Languages:** Bulgarian natively; English/Latin words are read with a Bulgarian accent
  (the models are Bulgarian-only — brand names and English phrases work, but don't expect a native English voice)
- **Text normalization:** numbers, dates, times, currency, units, phone numbers and abbreviations are read out correctly
- **Stress marks:** automatic (18 MB ONNX stress model, no dictionary); mark rare words with `+` before the stressed
  vowel (`муз+ика`) or an accent (`му́зика`) — any other `+` is read as „плюс“. Your own marks always win (bgmtts2 0.4.8),
  a word may keep marks on several vowels (`дво̀ета̀жен`), and `U+0331` right after a word reads it without a stress
  (`според̱`); since 0.4.9 a marked word is never expanded as an abbreviation (`кро́ул.` is not „кроулица“, while `ул. Раковски` still is)
- **Speed:** ~15–20x faster than real time on a modest CPU (`RTF ≈ 0.06`); above `1.2` the speech is generated at
  normal tempo and then sped up with the pitch kept, so fast announcements stay clear
- **License:** both models and their code are **MIT** — free for any use, including commercial

## Voices

| Voice (`voice:` in HA) | Глас | Model | Character |
|---|---|---|---|
| `woman` | Жена | bgmtts2 | first female voice, neutral |
| `man` | Мъж | bgmtts2 | first male voice |
| `woman2` | Жена 2 | bgmtts2 | warmer and calmer |
| `man2` | Мъж 2 | bgmtts2 | lower and softer |
| `woman3` | Жена 3 | bgmtts2 | clear and lively — good for announcements |
| `classic-woman` | Класическа жена | bgmtts | the original bgmtts voice |
| `classic-man` | Класически мъж | bgmtts | the original bgmtts voice |

Other spellings are accepted too: `жена`, `мъж`, `жена2`, `жена 3`, `bgmtts-woman`, `v2-man2`,
`woman-classic`… Anything unknown falls back to the configured default voice.

## Repo layout

| Path | What |
|---|---|
| `repository.yaml` | Home Assistant OS **custom add-on repository** manifest (repo root = required location) |
| `haos/bg-tts/` | The HAOS add-on: `config.yaml`, `Dockerfile`, `run.sh` and the server package |
| `haos/bg-tts/bgwyoming/` | The Wyoming server Python package (also usable standalone) |
| `haos/bg-tts/wheels/` | The `bgmtts` / `bgmtts2` wheels (not on PyPI) vendored so builds do not depend on Hugging Face URLs |
| `haos/bg-tts/models.lock.json` | Every upstream file pinned to a commit + sha256 |
| `haos/bg-tts/fetch_models.py` | Downloads and verifies those files while the image is built |
| `.github/workflows/` | Builds the multi-arch images with the models inside → `ghcr.io`, plus a model mirror job |
| `scripts/vendor_artifacts.py` | Refresh the pins / re-vendor the wheels when a new bgmtts version appears |
| `scripts/test_client.py` | Standalone Wyoming client to test the server without Home Assistant |
| `docs/RELEASING.md` | How the prebuilt images work and how to publish a version |

## Install on Home Assistant OS

1. In Home Assistant: **Settings → Devices & Services → Add-ons → ⋮ (top right) →
   Repositories**, add `https://github.com/Tvel/ha-bg-tts` and reload add-on stores.
2. Install **BG TTS (Bulgarian voice)** from the add-on store and start it.
   - Home Assistant **pulls a ready-made image** (`ghcr.io/tvel/ha-bg-tts`, one image with both
     amd64 and arm64 inside — it gets the right one automatically): the code and
     all model files are inside it, so there is **no first-start download and no Hugging Face
     access** — nothing breaks when the model author uploads a new version.
     The image is ~185 MB (90 MB of models); download it once over the network, then it is cached.
   - Check the add-on **Log**: it should say `Using the model files built into the image`, then
     `bgmtts2 ready` and `bgmtts ready` a moment later.
3. Start the add-on. It announces itself via **mDNS** (`_wyoming._tcp`), so Home Assistant
   should pop up a **"New device found — bgmtts"** discovery card — click **Add**.
   (If you prefer manual: **Settings → Devices & Services → Add Integration → Wyoming Protocol**,
   host = the IP of your Home Assistant VM — **not** `localhost` — port `10300`.)
4. The TTS provider **bgmtts** appears automatically
   (**Settings → Voice assistants → Text-to-speech speech output → bgmtts**).
   Pick a voice per assistant, or in automations:

```yaml
action: tts.speak
target:
  entity_id: tts.bgmtts
data:
  media_player_entity_id: media_player.living_room
  language: bg
  voice: woman          # man, woman2, man2, woman3, classic-woman, classic-man
  message: "Добър вечер! Всички врати са затворени."
```

The voice tags work in the message text as well, so one automation can speak a dialogue:

```yaml
  voice: woman
  message: "[мъж2] Имаш ли ключа? [жена2] — Тук е, в чантата."
```

### Add-on options

| Option | Default | Meaning |
|---|---|---|
| `voice` | `woman` | Voice used when the client does not request one |
| `model` | `both` | `both` (7 voices), `bgmtts2` (5 voices) or `bgmtts` (2 classic voices) |
| `model_size` | `full` | bgmtts2 copy: `full` = 45 MB, `small` = 15 MB (nearly the same sound, less RAM) |
| `speed` | `1.0` | Speech rate multiplier (0.5–2.0) |
| `threads` | `0` | onnxruntime threads (0 = auto) |
| `discover` | `true` | Announce via mDNS so Home Assistant auto-discovers the integration |
| `debug` | `false` | Verbose logging |

Stress marking is not an add-on option: both models ship a single 18 MB stress model and it
always runs. Standalone you can still switch it off with `--stress none` (only your own `+` marks).

**Memory:** both models loaded at once need roughly 250 MB RAM. If that is too much for your VM,
set `model: bgmtts2` (about 200 MB, 5 voices), and `model_size: small` trims it further.

## Run standalone (no Home Assistant)

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install haos/bg-tts/wheels/*.whl wyoming zeroconf   # the vendored wheels, no Hugging Face URL needed

PYTHONPATH=haos/bg-tts python -m bgwyoming --uri tcp://0.0.0.0:10300 --models both --discover

# in another terminal — see all voices and synthesize a WAV to listen to:
python scripts/test_client.py --describe
python scripts/test_client.py "Здравейте! Как сте днес?" --voice woman2 -o hello.wav
python scripts/test_client.py "[мъж] Добре съм. [жена] И аз!" --voice woman -o dialogue.wav
```

Server flags: `--models`, `--voice`, `--bgmtts2-small`, `--stress`, `--speed`, `--threads`,
`--model-dir` (offline folder with the `.onnx` files of both models), `--discover`/`--discover-name`
(mDNS), `--debug` — see `python -m bgwyoming --help`.

## Notes & troubleshooting

- **No audio / empty wav:** check the server log; a synthesis failure is sent back as a
  Wyoming `error` event and shown by HA as a TTS error.
- **`Address already in use`:** another Wyoming service (e.g. the Piper add-on) uses 10300 —
  change the port in `haos/bg-tts/config.yaml`, `run.sh` and the HA integration.
- **Voice `woman2` (or `classic-*`) is refused:** the model that serves it is not enabled —
  a voice from `bgmtts2` is unavailable with `model: bgmtts` (and vice versa). The only exception
  is `woman`/`man`, which fall back to the classic model when `bgmtts2` is off.
- **`[жена2]` is read out loud:** mid-text voice tags are a bgmtts2 feature — with a
  `classic-*` voice the brackets are spoken as text.
- **Pronunciation:** English words sound Bulgarian-accented by design; to force a word to stay
  in English the models have no switch — Bulgarian reading is the only mode.
- **Model updates:** the wheels are vendored in `haos/bg-tts/wheels/` and the `.onnx` files are
  pinned by commit + sha256 in `haos/bg-tts/models.lock.json`; both are baked into the published
  image. Updating the models is therefore a repo change (`scripts/vendor_artifacts.py`, then a new
  add-on version), never something that happens on your Home Assistant by itself.
  Upgrading from ≤ 0.4.x? The old `/data/huggingface` cache (~93 MB) is not used any more and can
  be deleted.
- **bgmtts2 0.4.2 – 0.4.9** is mostly pronunciation work, no new voices and no API changes:
  a stress mark is now part of its word for the abbreviation rules, so `кро́ул.` is not read
  „кроулица“ and `анана́с. Тя` not „ананасело“, while abbreviations on their own (`ул. Раковски`,
  `с. Лозен`) still are (0.4.9);
  a hand-placed stress mark always wins and marks on several vowels of one word are all kept,
  `U+0331` after a word means „no stress“ (0.4.8); six rules for the stress that depends on the
  neighbouring words — „спо́ред“ and „като“ are unstressed, the subject „те“ and „сто“ are stressed,
  the article after a feminine noun carries the stress („заповедта́“), a verb after „ще“ / „да“ is said with „ъ“
  („ще мълча“, „да държа“), and a noun after a number takes its count form („четиридесет съ́да“,
  „двама си́на“) (0.4.7); numbers of 13+ digits (ISBN, barcodes, card numbers) are read digit by
  digit instead of failing, `1 000 000 000` is „един милиард“ and „трилион“ is known (0.4.6);
  „не“ keeps its own stress before adjectives, adverbs, comparatives, prepositions, conjunctions and
  pronouns („не малко“, „не по-малки“, „не за“, „не той“) while it stays unstressed before verbs
  („не знае“) (0.4.4, 0.4.5); ordinary words are no longer cut in two with two stresses
  („подозрението“, „географът“), „б. пр.“ / „бел. ред.“ / „б. а.“ are read out in full (0.4.3);
  a stressed final „а“ / „я“ is said „ъ“ where the standard speech has it („четат“, „града“,
  „частта“), and letters of other Cyrillic alphabets (ы, ў, ђ, є …) are read with the nearest
  Bulgarian ones instead of refusing the sentence (0.4.2).
- **bgmtts2 0.4.0 / 0.4.1** added the fifth voice `жена3` / `woman3` and kept only the small
  18 MB stress model; 0.3.x added the 15 MB `small` copy, and 0.3.0 fixed the pauses
  (no stretched sounds before a comma, no faint echo after words) and softened the sibilants.
- **bgmtts 0.3.2** keeps only the **small** stress model (18 MB): `base` (100 MB) and `large` (238 MB)
  are gone from the Hugging Face repo — on new text the small one is more accurate. Since there is now
  exactly one model, the add-on has no `stress` option any more (a leftover value in the stored
  configuration is ignored; delete a stale `stress_large.onnx` from `/data/huggingface` to free space).
- **bgmtts 0.3.1** reads money with cents/stotinki (`14,80 лв.` → „четиринайсет лева и
  осемдесет стотинки“), currency after scale words (`млн.`, `млрд.`, `хил.`), times
  (`18:30 ч.` → „осемнайсет часа и трийсет минути“) and address abbreviations
  (`ет.`, `ап.`, `бл.`, `вх.`), and drops the extra „и“ in large numbers
  (no more „двеста и педесет хиляди“).
- **bgmtts 0.3.0** fixed number reading (`1 234,56`, phone numbers, „и“ before
  thousands/millions), never fails on a stray `+`, names symbols (`?`, `...`, `=`, `#`, `@`,
  „Д-р“), shortens the gap between words to 25 ms and keeps the pitch when `speed` is above 1.2.

## Add-on changes

- **0.5.2** bgmtts2 **0.4.9** — a hand-placed stress mark now also protects the word from the
  abbreviation rules: `кро́ул.` is read as the English loanword, not as „кроулица“, and `анана́с. Тя`
  does not become „ананасело“, while abbreviations on their own (`ул. Раковски`, `с. Лозен`) are
  still read out as before. Same 7 voices, same options, same model files and download size.

- **0.5.1** the image is published under the repository name as a **single multi-arch image**:
  `ghcr.io/tvel/ha-bg-tts:<version>` with `linux/amd64` and `linux/arm64` in one manifest list
  (the two native builds are still pushed as `<version>-amd64` / `<version>-aarch64` and merged).
  Nothing else changes.

- **0.5.0** the add-on is **published as a prebuilt Docker image** (`image:` in `config.yaml`) with
  the wheels and all model files inside, built by GitHub Actions for `amd64` and `aarch64`.
  Installing or updating no longer builds on the device and never downloads from Hugging Face —
  the disappearance of an old `resolve/main/...` wheel or model file can no longer break an install.
  First start is instant (`Using the model files built into the image`). Behaviour, voices and
  options are unchanged; if a hand-built image has no models, the old `/data` download fallback
  still kicks in.

- **0.4.8** bgmtts2 **0.4.8** — better stress and numbers, same 7 voices and same options:
  context-aware stress rules („спо́ред“, „заповедта́“, „ще мълча“, „двама си́на“), own stress for „не“,
  words no longer split in two, 13+ digit numbers read digit by digit, and hand-placed stress marks
  that always win (`муз+ика`, `дво̀ета̀жен`, `според̱`). No model files were added or removed, so the
  download size is unchanged.
- **0.4.0** serves **bgmtts2** next to **bgmtts**: 7 voices (`woman`, `man`, `woman2`, `man2`,
  `woman3`, `classic-woman`, `classic-man`), mid-text voice tags and direct speech.
  **`woman` and `man` are now the bgmtts2 voices** — they were the original bgmtts ones; use
  `classic-woman` / `classic-man` to keep the previous sound. The `tts.bgmtts` entity and the
  Wyoming program name stay the same, so existing automations keep working.
- **0.3.2** bgmtts 0.3.2, `stress` option removed (one 18 MB stress model left).
