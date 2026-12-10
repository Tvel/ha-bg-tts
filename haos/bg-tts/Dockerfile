# Debian-based image: onnxruntime wheels need glibc (not available on Alpine/musl)
# and multi-arch (amd64 + aarch64) wheels are published for manylinux.
FROM python:3.12-slim

# Home Assistant OS add-on labels (the builder replaces VERSION with the add-on version)
LABEL io.hass.version="VERSION" io.hass.type="addon" io.hass.arch="aarch64|amd64"

# Pin the bgmtts wheels from the Hugging Face repos (no PyPI packages):
#   bgmtts  — 2 classic voices, 12 MB model
#   bgmtts2 — 5 voices, direct speech, more expressive, 45 MB model (15 MB small copy)
RUN pip install --no-cache-dir \
        "bgmtts @ https://huggingface.co/monydochev/bgmtts/resolve/main/bgmtts-0.3.2-py3-none-any.whl" \
        "bgmtts2 @ https://huggingface.co/monydochev/bgmtts2/resolve/main/bgmtts2-0.4.8-py3-none-any.whl" \
        wyoming \
        zeroconf

WORKDIR /app
COPY bgwyoming/ /app/bgwyoming/
COPY run.sh /app/run.sh
RUN chmod +x /app/run.sh

# The Wyoming models are downloaded to /data (add-on persistent storage) on first start
ENV PYTHONUNBUFFERED=1

CMD ["/app/run.sh"]
