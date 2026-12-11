# Debian-based image: onnxruntime wheels need glibc (not available on Alpine/musl)
# and multi-arch (amd64 + aarch64) wheels are published for manylinux.
FROM python:3.12-slim

# Home Assistant OS add-on labels. The add-on builder (and our GitHub Actions build)
# pass BUILD_VERSION / --label io.hass.version, so the default only shows up in a plain
# `docker build` without arguments.
ARG BUILD_VERSION=dev
LABEL io.hass.version="${BUILD_VERSION}" io.hass.type="addon" io.hass.arch="aarch64|amd64"

# ---------------------------------------------------------------------------
# espeak-ng: bgmtts3 calls the `espeak-ng` binary to get the sounds of English
# words (without it they are read with Bulgarian sounds). It is GPL-3 and stays
# a separate distro package — the MIT models only shell out to it.
# ---------------------------------------------------------------------------
RUN apt-get update \
    && apt-get install -y --no-install-recommends espeak-ng \
    && rm -rf /var/lib/apt/lists/*

# ---------------------------------------------------------------------------
# Code: the bgmtts wheels are vendored in ./wheels (see wheels/README.md).
# They are not on PyPI, and a `huggingface.co/.../resolve/main/<pkg>-0.3.2-...whl`
# URL stops working as soon as the author uploads a newer wheel, so the image
# installs what is in git and only verifies the checksums.
# ---------------------------------------------------------------------------
COPY models.lock.json /opt/bg-tts/models.lock.json
COPY fetch_models.py /opt/fetch_models.py
COPY wheels/ /opt/wheels/
RUN python /opt/fetch_models.py --only-wheels --wheels-dir /opt/wheels \
            --lock /opt/bg-tts/models.lock.json \
    && pip install --no-cache-dir /opt/wheels/*.whl wyoming zeroconf \
    && rm -rf /opt/wheels

# ---------------------------------------------------------------------------
# Models: ~160 MB of .onnx files pinned by commit + sha256 in the lock file, baked
# into the image. Home Assistant pulls the finished image from ghcr.io (config.yaml
# `image:`), so an install never touches Hugging Face: no first-start download and
# nothing breaks when the author renames or removes a file upstream.
# BG_MODELS_MIRROR can point at a flat mirror of the files (a GitHub release, see
# .github/workflows/mirror-models.yaml) if a pinned revision ever stops being served.
# ---------------------------------------------------------------------------
ENV BG_MODELS_DIR=/usr/share/bgmodels
RUN python /opt/fetch_models.py --dir "$BG_MODELS_DIR" --lock /opt/bg-tts/models.lock.json \
    && ln -s ../stress_small.onnx "$BG_MODELS_DIR/bgmtts3/stress_small.onnx" \
    && rm -rf /opt/bg-tts /opt/fetch_models.py

WORKDIR /app
COPY bgwyoming/ /app/bgwyoming/
COPY run.sh /app/run.sh
RUN chmod +x /app/run.sh

# The Wyoming port and voices come from /data/options.json at start (see run.sh).
# If the baked models are ever incomplete, run.sh falls back to downloading them
# into the add-on's persistent /data folder, like before.
ENV PYTHONUNBUFFERED=1

CMD ["/app/run.sh"]
