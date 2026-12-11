# Vendored wheels

`bgmtts`, `bgmtts2` and `bgmtts3` are not published on PyPI — the authors ship them as wheels
inside their Hugging Face repos, and a `resolve/main/<pkg>-<version>-py3-none-any.whl` URL breaks
the moment they upload a newer version (the old file is replaced). So the wheels we build
against are kept here, checksummed in `../models.lock.json`.

All three models and their code are **MIT licensed** (see the `LICENSE` files in
[monydochev/bgmtts](https://huggingface.co/monydochev/bgmtts),
[monydochev/bgmtts2](https://huggingface.co/monydochev/bgmtts2) and
[monydochev/bgmtts3](https://huggingface.co/monydochev/bgmtts3)); redistributing the wheels
with this add-on is permitted by that license. (bgmtts3's English pronunciation calls the
separate GPL-3 `espeak-ng` binary, which the image installs from Debian — it is not part of
the wheel.)

The `.onnx` model files are **not** here — they are ~160 MB and are downloaded while building
the Docker image (`../fetch_models.py` + `../models.lock.json`).

## Updating to a new bgmtts / bgmtts2 / bgmtts3 version

```bash
# 1. point the lock at the new files (uses the Hugging Face API, writes models.lock.json)
python3 scripts/vendor_artifacts.py lock --dry-run     # look first
python3 scripts/vendor_artifacts.py lock

# 2. refresh the wheels in this folder from the pinned revisions
python3 scripts/vendor_artifacts.py wheels

# 3. check everything
python3 scripts/vendor_artifacts.py check
```

Then bump `version` in `../config.yaml`, commit `models.lock.json` + these wheels, and tag
a release — the CI build will pick the new pins up (see `docs/RELEASING.md`).

If a pinned revision is fetched successfully but its content no longer matches the lock,
the build fails on purpose: someone changed the model bytes upstream.
