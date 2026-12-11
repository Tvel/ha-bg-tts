#!/usr/bin/env python3
"""Download and verify the bgmtts / bgmtts2 files that the add-on image bakes in.

Why this exists: the models and the wheels live in somebody else's Hugging Face
repos, and files there are replaced or removed whenever the owner uploads a new
version. A URL like ``resolve/main/bgmtts-0.3.2-py3-none-any.whl`` is therefore
not a durable dependency.

So every artifact we need is pinned in ``models.lock.json``:

* ``revision`` — the exact Hugging Face commit that still contains the file
* ``sha256``   — the content hash (verified here, so a silent swap upstream fails the build)
* ``dir``      — optional subfolder of ``--dir`` (bgmtts3 reuses bgmtts2's file names)
* ``mirror_name`` — optional alias under which the flat mirror serves the file

The image build (GitHub Actions) runs this script, the ~90 MB of ``.onnx`` files
end up in a layer and Home Assistant only ever pulls the finished image from
ghcr.io — no Hugging Face access on the device, at install or at first start.

Usage:
    python3 fetch_models.py --dir /usr/share/bgmodels             # fetch what is missing
    python3 fetch_models.py --dir models --verify-only            # check a folder, no network
    python3 fetch_models.py --only-wheels --wheels-dir wheels     # check the vendored wheels

Environment:
    BG_MODELS_MIRROR   base URL of a flat mirror of the model files, tried first,
                       e.g. https://github.com/Tvel/ha-bg-tts/releases/download/models-latest
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_LOCK = HERE / "models.lock.json"
HF_BASE = "https://huggingface.co"
USER_AGENT = "bgvoice-fetch-models/1.0"
TIMEOUT = 60
RETRIES = 3


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def local_path(artifact: dict, directory: Path) -> Path:
    """Where an artifact lives under --dir (bgmtts3 files sit in the bgmtts3/ subfolder)."""
    return directory / artifact.get("dir", "") / artifact["file"]


def artifact_label(artifact: dict) -> str:
    sub = artifact.get("dir")
    return f"{sub}/{artifact['file']}" if sub else artifact["file"]


def candidate_urls(artifact: dict, mirror: str | None, allow_floating: bool) -> list[str]:
    """URLs to try for one artifact, best (pinned) first."""
    name = artifact["file"]
    urls: list[str] = []

    if mirror:
        # the mirror is flat (GitHub release assets), so colliding names are aliased
        urls.append(f"{mirror.rstrip('/')}/{artifact.get('mirror_name', name)}")

    repo = artifact["repo"]
    revision = artifact.get("revision")
    if revision:
        urls.append(f"{HF_BASE}/{repo}/resolve/{revision}/{name}")
    if allow_floating or not revision:
        urls.append(f"{HF_BASE}/{repo}/resolve/main/{name}")

    return urls


def download(url: str, target: Path) -> None:
    """Download url to target atomically (temp file + rename), with retries."""
    target.parent.mkdir(parents=True, exist_ok=True)
    last_error: Exception | None = None

    for attempt in range(1, RETRIES + 1):
        fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), suffix=".part")
        os.close(fd)
        tmp = Path(tmp_name)
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response, tmp.open("wb") as out:
                total = response.headers.get("Content-Length")
                seen = 0
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
                    seen += len(chunk)
                    if total:
                        pct = 100.0 * seen / int(total)
                        print(
                            f"\r    {url.rsplit('/', 1)[-1]}: {seen / 1e6:6.1f} MB ({pct:3.0f}%)",
                            end="",
                            flush=True,
                        )
            print()
            tmp.chmod(0o644)  # mkstemp creates 0600; the model files are world-readable
            tmp.replace(target)
            return
        except Exception as err:  # noqa: BLE001 - retried, then reported
            tmp.unlink(missing_ok=True)
            last_error = err
            print(f"\n    attempt {attempt}/{RETRIES} failed for {url}: {err}")
            if attempt < RETRIES:
                time.sleep(2 * attempt)

    raise RuntimeError(f"could not download {url}: {last_error}")


def check(artifact: dict, path: Path) -> str | None:
    """Return an error string when the file is missing or does not match the lock."""
    if not path.is_file():
        return "missing"

    size = artifact.get("bytes")
    if size is not None and path.stat().st_size != size:
        return f"size {path.stat().st_size} != {size}"

    expected = artifact.get("sha256")
    if expected:
        actual = sha256_of(path)
        if actual != expected:
            return f"sha256 {actual[:16]}... != {expected[:16]}..."

    return None


def ensure(artifact: dict, directory: Path, mirror: str | None, allow_floating: bool) -> str:
    """Make sure one artifact is present and correct under directory; return a status tag."""
    name = artifact["file"]
    path = local_path(artifact, directory)
    problem = check(artifact, path)
    if problem is None:
        print(f"  = {artifact_label(artifact)} (already there, verified)")
        return "cached"

    print(f"  - {artifact_label(artifact)}: {problem}, fetching...")
    urls = candidate_urls(artifact, mirror, allow_floating)
    errors: list[str] = []

    for url in urls:
        try:
            download(url, path)
        except Exception as err:  # noqa: BLE001
            errors.append(f"{url}: {err}")
            continue

        problem = check(artifact, path)
        if problem is None:
            print(f"    ok: {artifact_label(artifact)} from {url.split('/')[2]}")
            return "downloaded"

        path.unlink(missing_ok=True)
        errors.append(f"{url}: {problem}")

    raise RuntimeError(
        f"could not get a verified copy of {artifact_label(artifact)}.\n    "
        + "\n    ".join(errors)
        + "\n    The file may have been removed from the Hugging Face repo: refresh the pin"
        " with scripts/vendor_artifacts.py lock, or use a mirror (BG_MODELS_MIRROR)."
    )


def verify_wheels(lock: dict, wheels_dir: Path) -> None:
    """Check the vendored wheels against the lock (they are committed to git)."""
    for artifact in lock.get("wheels", []):
        path = wheels_dir / artifact["file"]
        problem = check(artifact, path)
        if problem:
            raise RuntimeError(
                f"wheel {artifact['file']} in {wheels_dir} is wrong ({problem})."
                " Re-vendor it with: python3 scripts/vendor_artifacts.py wheels."
            )
        print(f"  = wheel {artifact['file']} (verified)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dir", default="models", help="folder to place the .onnx files in")
    parser.add_argument("--lock", default=str(DEFAULT_LOCK), help="artifact lock file (JSON)")
    parser.add_argument("--mirror", default=os.environ.get("BG_MODELS_MIRROR"), help="flat mirror base URL")
    parser.add_argument("--wheels-dir", default=None, help="also verify the wheels in this folder")
    parser.add_argument(
        "--only-wheels",
        action="store_true",
        help="just verify the wheels in --wheels-dir against the lock (no models, no network)",
    )
    parser.add_argument("--verify-only", action="store_true", help="never touch the network, fail if incomplete")
    parser.add_argument(
        "--print-mirror-assets",
        action="store_true",
        help="print 'path#asset-name' for every model file (for gh release upload to a flat mirror) and exit",
    )
    parser.add_argument(
        "--allow-floating",
        action="store_true",
        help="also try resolve/main when the pinned revision is gone (hash still checked)",
    )
    args = parser.parse_args()

    lock = json.loads(Path(args.lock).read_text(encoding="utf-8"))
    directory = Path(args.dir)
    directory.mkdir(parents=True, exist_ok=True)

    if args.print_mirror_assets:
        for artifact in lock["models"]:
            print(f"{local_path(artifact, directory)}#{artifact.get('mirror_name', artifact['file'])}")
        return 0

    if args.only_wheels:
        if not args.wheels_dir:
            parser.error("--only-wheels needs --wheels-dir")
        try:
            verify_wheels(lock, Path(args.wheels_dir))
        except RuntimeError as err:
            print(f"error: {err}", file=sys.stderr)
            return 1
        return 0

    print(f"Models -> {directory} (lock: {Path(args.lock).name})")

    if args.verify_only:
        for artifact in lock["models"]:
            problem = check(artifact, local_path(artifact, directory))
            if problem:
                print(f"  ! {artifact_label(artifact)}: {problem}", file=sys.stderr)
                return 1
        print("All model files present and verified.")
        if args.wheels_dir:
            verify_wheels(lock, Path(args.wheels_dir))
        return 0

    downloaded = cached = 0
    for artifact in lock["models"]:
        if ensure(artifact, directory, args.mirror, args.allow_floating) == "downloaded":
            downloaded += 1
        else:
            cached += 1

    total = sum(int(artifact["bytes"]) for artifact in lock["models"])
    print(f"{len(lock['models'])} model files, {total / 1e6:.0f} MB ({downloaded} new, {cached} cached)")

    if args.wheels_dir:
        verify_wheels(lock, Path(args.wheels_dir))

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as err:
        print(f"error: {err}", file=sys.stderr)
        raise SystemExit(1) from err
