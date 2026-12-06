# BG TTS — Bulgarian voice for Home Assistant

A **Wyoming protocol text-to-speech server** for Home Assistant using the
[monydochev/bgmtts](https://huggingface.co/monydochev/bgmtts) model:
two Bulgarian voices (woman / man) running fully locally on CPU.

- **Voices:** `woman` (жена, default) and `man` (мъж), selectable per Assist pipeline or per `tts.speak` call
- **Languages:** Bulgarian natively; English/Latin words are read with a Bulgarian accent
  (the model is Bulgarian-only — brand names and English phrases work, but don't expect a native English voice)
- **Text normalization:** numbers, dates, times, currency, units, phone numbers and abbreviations are read out correctly
- **Stress marks:** automatic (18 MB ONNX stress model, no dictionary); mark rare words with `+` before the stressed
  vowel (`муз+ика`) or an accent (`му́зика`) — any other `+` is read as „плюс“
- **Speed:** ~15x faster than real time on a modest CPU (`RTF ≈ 0.06`); above `1.2` the speech is generated at
  normal tempo and then sped up with the pitch kept, so fast announcements stay clear
- **License:** bgmtts is **MIT** — free for any use, including commercial

## Repo layout

| Path | What |
|---|---|
| `repository.yaml` | Home Assistant OS **custom add-on repository** manifest (repo root = required location) |
| `haos/bg-tts/` | The HAOS add-on: `config.yaml`, `Dockerfile`, `run.sh` and the server package |
| `haos/bg-tts/bgwyoming/` | The Wyoming server Python package (also usable standalone) |
| `scripts/test_client.py` | Standalone Wyoming client to test the server without Home Assistant |

## Install on Home Assistant OS

1. In Home Assistant: **Settings → Devices & Services → Add-ons → ⋮ (top right) →
   Repositories**, add `https://github.com/Tvel/ha-bg-tts` and reload add-on stores.
2. Install **BG TTS (Bulgarian voice)** from the add-on store and start it.
   - The **first start downloads ~30 MB of model files** (12 MB voice model + 18 MB stress model)
     into the add-on's `/data` folder.
   - Check the add-on **Log** until you see `bgmtts ready`.
3. Start the add-on. It announces itself via **mDNS** (`_wyoming._tcp`), so Home Assistant
   should pop up a **"New device found — bgmtts"** discovery card — click **Add**.
   (If you prefer manual: **Settings → Devices & Services → Add Integration → Wyoming Protocol**,
   host = the IP of your Home Assistant VM — **not** `localhost` — port `10300`.)
4. The TTS provider **bgmtts** appears automatically
   (**Settings → Voice assistants → Text-to-speech speech output → bgmtts**).
   Pick the **Жена / Woman** or **Мъж / Man** voice per assistant, or in automations:

```yaml
action: tts.speak
target:
  entity_id: tts.bgmtts
data:
  media_player_entity_id: media_player.living_room
  language: bg
  voice: woman            # or: man
  message: "Добър вечер! Всички врати са затворени."
```

### Add-on options

| Option | Default | Meaning |
|---|---|---|
| `voice` | `woman` | Voice used when the client does not request one |
| `speed` | `1.0` | Speech rate multiplier (0.5–2.0) |
| `threads` | `0` | onnxruntime threads (0 = auto) |
| `discover` | `true` | Announce via mDNS so Home Assistant auto-discovers the integration |
| `debug` | `false` | Verbose logging |

Stress marking is not an add-on option: bgmtts 0.3.2 ships a single 18 MB stress model and it
always runs. Standalone you can still switch it off with `--stress none` (only your own `+` marks).

## Run standalone (no Home Assistant)

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install "bgmtts @ https://huggingface.co/monydochev/bgmtts/resolve/main/bgmtts-0.3.2-py3-none-any.whl" wyoming

PYTHONPATH=haos/bg-tts python -m bgwyoming --uri tcp://0.0.0.0:10300 --stress small --discover

# in another terminal — synthesize a WAV to listen to:
python scripts/test_client.py "Здравейте! Как сте днес?" --voice woman -o hello.wav
python scripts/test_client.py --describe
```

Server flags: `--voice`, `--stress`, `--speed`, `--threads`, `--model-dir` (offline folder with
the `.onnx` files), `--discover`/`--discover-name` (mDNS), `--debug` — see `python -m bgwyoming --help`.

## Notes & troubleshooting

- **No audio / empty wav:** check the server log; a synthesis failure is sent back as a
  Wyoming `error` event and shown by HA as a TTS error.
- **`Address already in use`:** another Wyoming service (e.g. the Piper add-on) uses 10300 —
  change the port in `haos/bg-tts/config.yaml`, `run.sh` and the HA integration.
- **Pronunciation:** English words sound Bulgarian-accented by design; to force a word to stay
  in English the model has no switch — Bulgarian reading is the only mode.
- **Model updates:** the container pins the bgmtts `0.3.2` wheel; the `.onnx` files are fetched
  from the Hugging Face repo at first start and cached in `/data` (delete `/data/huggingface`
  to force a refresh).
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
