# Releasing BG TTS

The add-on ships as a **prebuilt Docker image**: the wheels *and* the ~160 MB of model files
are inside the image, Home Assistant pulls it from `ghcr.io`, and nothing on the device ever
downloads anything from Hugging Face.

This is what makes installs independent of upstream changes: `bgmtts` / `bgmtts2` / `bgmtts3` are not on
PyPI, they are wheels and `.onnx` files in the authors' Hugging Face repos, and files there
are replaced or removed whenever a new version is uploaded.

```
Hugging Face ──(pinned by commit + sha256 in models.lock.json)──► GitHub Actions build
                                    │
             ghcr.io/tvel/ha-bg-tts:<version>            one manifest list ("image").
              ├── linux/amd64  ◄── built on an x86 runner   Two native builds are pushed as
              └── linux/arm64  ◄── built on an arm64 runner <version>-amd64 / <version>-aarch64
                                    │                        and merged by `imagetools create`
                                    ▼
                        Home Assistant pulls (config.yaml `image:`)
```

## Why it works

`haos/bg-tts/config.yaml` sets

```yaml
image: "ghcr.io/tvel/ha-bg-tts"
```

With `image` present the supervisor does **not** build the add-on on the device — it pulls
`<image>:<version from config.yaml>`. The name is a **manifest list** with two entries, and
`supervisor/docker/interface.py::install()` pulls with `platform=MAP_ARCH[arch]`
(`linux/amd64` / `linux/arm64`), so the registry hands each device its own child image — no
`{arch}` placeholder needed. Without `image` the supervisor clones the repo and runs
`docker build` on your Home Assistant box, which is why older versions needed Hugging Face at
install time.

Consequences:

* the image for **every version you publish must exist in ghcr.io before the new
  `config.yaml` reaches users** — build first, then let the store see the version bump;
* both architectures have to be built (`amd64`, `aarch64` — matching `arch:` in `config.yaml`);
* `io.hass.version` / `io.hass.type` / `io.hass.arch` labels are set by the workflow;
* installs download ~255 MB instead of ~93 MB, but once, from a registry you control —
  and there is no first-start wait for synthesis to become available.

## Release a new version

```bash
# 0. (only when bgmtts/bgmtts2/bgmtts3 got a new release) refresh the pins
python3 scripts/vendor_artifacts.py lock --dry-run   # review the new revisions + hashes
python3 scripts/vendor_artifacts.py lock
python3 scripts/vendor_artifacts.py wheels
python3 scripts/vendor_artifacts.py check

# 1. bump version in haos/bg-tts/config.yaml (0.5.0 -> 0.5.1) and commit
# 2. tag it: the tag must equal the add-on version, the workflow checks this
git tag v0.5.1 && git push origin v0.5.1

# 3. watch .github/workflows/docker-images.yaml, then make the change public
#    (merge to the default branch / publish the release) so the add-on store picks it up
```

The workflow builds both architectures natively (no QEMU), pushes them as
`ghcr.io/tvel/ha-bg-tts:<version>-amd64` / `-aarch64`, merges those two manifests into
`ghcr.io/tvel/ha-bg-tts:<version>` (+ `:latest`) with `docker buildx imagetools create`, and then
a smoke job pulls the **merged** name on each architecture — which also proves the manifest list
works the way Home Assistant will use it — and requires `bgmtts3 ready`, `bgmtts ready` and
"built into the image" in the log, plus a working `espeak-ng` in the image. Only after those jobs
are green should the version bump become visible to users.

To rebuild an already-pushed tag (cache eviction, a patched base image, a failed run): **Actions →
Build add-on images → Run workflow**, on the commit the tag points at. It reads the version from
`config.yaml`, so it republishes the same tags. Leave the mirror out of this path — it is a
separate manual workflow, so a release build never depends on another file existing at that ref.

One-time repository setup:

* GitHub Actions needs `packages: write` (already set) — the built-in `GITHUB_TOKEN` pushes to
  ghcr.io. For a **public** repository the packages are public too, which is what Home
  Assistant needs; check `ghcr.io/settings` the first time.
* the workflow uses `ubuntu-24.04-arm` for the aarch64 image. If your plan has no arm64
  runners, switch that matrix entry to `ubuntu-latest` and add `docker/setup-qemu-action@v3`
  before buildx (slower, same result).

## If upstream deletes a file

The pins are `resolve/<commit>/<file>` URLs plus sha256, which keeps working after the author
uploads a new version *as long as Hugging Face still serves that commit*. It can stop serving
it if the repository goes inactive and its old LFS data is cleaned up. Two defences:

1. **Mirror.** `.github/workflows/mirror-models.yaml` uploads all locked files as assets of the
   `models-latest` release, served flat from
   `https://github.com/Tvel/ha-bg-tts/releases/download/models-latest/<file>`. It is a manual
   workflow on purpose — run it from **Actions → Mirror pinned models → Run workflow** whenever
   `models.lock.json` changes, so the mirror is already complete before you ever need it.
2. **Build from the mirror.** `haos/bg-tts/fetch_models.py` tries
   `BG_MODELS_MIRROR` first when it is set:

   ```bash
   BG_MODELS_MIRROR=https://github.com/Tvel/ha-bg-tts/releases/download/models-latest \
     docker build haos/bg-tts
   ```

   Because the sha256 pins are still enforced, a mirror cannot silently change your models.

If the build fails with `could not get a verified copy of <file>`:

* *hash mismatch* — someone replaced the bytes of a file upstream; that is the pin doing its
  job. Re-pin on purpose with `scripts/vendor_artifacts.py lock` and test.
* *404 everywhere* — the revision is gone: re-pin to the current `main`, or restore the mirror
  from a previously downloaded copy.

## Local build and run

```bash
docker build -t bg-tts:dev haos/bg-tts            # downloads ~160 MB of models while building

mkdir -p /tmp/bgdata
echo '{"port":10300,"voice":"woman","model":"both","model_size":"full"}' > /tmp/bgdata/options.json
docker run --rm -v /tmp/bgdata:/data -p 10300:10300 bg-tts:dev

python3 scripts/test_client.py "Здравейте!" --describe -o /tmp/out.wav
```

To build against models you already have cached (no HF traffic at all):

```bash
python3 haos/bg-tts/fetch_models.py --dir /tmp/bgmodels   # or point BG_MODELS_MIRROR at a mirror
```

## Upgrading existing installs (≤ 0.4.x)

Nothing to do: 0.5.0 pulls the new image and the log starts with
`Using the model files built into the image: /usr/share/bgmodels`. The old first-start cache in
the add-on data folder (`/data/huggingface`, ~93 MB) is no longer used — it can be deleted from
the add-on's storage if you want the space back. It is only used again as a fallback when an
image has no models in it (a hand-built image, for instance).
