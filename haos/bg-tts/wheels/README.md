# Vendored wheels

`bgmtts` and `bgmtts2` are not published on PyPI — the authors ship them as wheels inside
their Hugging Face repos, and a `resolve/main/<pkg>-<version>-py3-none-any.whl` URL breaks
the moment they upload a newer version (the old file is replaced). So the wheels we build
against are kept here, checksummed in `../models.lock.json`.

Both models and their code are **MIT licensed** (see the `LICENSE` files in
[monydochev/bgmtts](https://huggingface.co/monydochev/bgmtts) and
[monydochev/bgmtts2](https://huggingface.co/monydochev/bgmtts2)); redistributing the wheels
with this add-on is permitted by that license.

The `.onnx` model files are **not** here — they are ~90 MB and are downloaded while building
the Docker image (`../fetch_models.py` + `../models.lock.json`).

## Updating to a new bgmtts / bgmtts2 version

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
