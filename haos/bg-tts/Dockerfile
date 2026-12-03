# Debian-based image: onnxruntime wheels need glibc (not available on Alpine/musl)
# and multi-arch (amd64 + aarch64) wheels are published for manylinux.
FROM python:3.12-slim

# Home Assistant OS add-on labels (the builder replaces VERSION with the add-on version)
LABEL io.hass.version="VERSION" io.hass.type="addon" io.hass.arch="aarch64|amd64"

# Pin the bgmtts wheel from the Hugging Face repo (no PyPI package)
RUN pip install --no-cache-dir \
        "bgmtts @ https://huggingface.co/monydochev/bgmtts/resolve/main/bgmtts-0.3.0-py3-none-any.whl" \
        wyoming \
        zeroconf

WORKDIR /app
COPY bgwyoming/ /app/bgwyoming/
COPY run.sh /app/run.sh
RUN chmod +x /app/run.sh

# The Wyoming models are downloaded to /data (add-on persistent storage) on first start
ENV PYTHONUNBUFFERED=1

CMD ["/app/run.sh"]
