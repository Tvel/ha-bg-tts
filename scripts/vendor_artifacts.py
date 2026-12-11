#!/usr/bin/env python3
"""Maintain the vendored artifacts of the BG TTS add-on.

The add-on depends on files that live in the authors' Hugging Face repos:

* two pure-python wheels (bgmtts, bgmtts2) — committed to ``haos/bg-tts/wheels/``
  (1.5 MB), so installing the code never depends on an HF URL that can 404;
* the ``.onnx`` models — ~90 MB, too big for git. They are downloaded while building
  the Docker image and baked into it (``haos/bg-tts/fetch_models.py``).

Both kinds are pinned in ``haos/bg-tts/models.lock.json`` by Hugging Face commit
(``revision``) and ``sha256``, because ``resolve/main/...`` URLs are replaced whenever
the owner uploads a new version.

bgmtts3 reuses bgmtts2's file names (``text.onnx``, ``decoder.onnx`` …) for different
files, so its artifacts get ``"dir": "bgmtts3"`` (a subfolder of the model dir) and a
``"mirror_name"`` (the flat mirror of a GitHub release cannot hold two ``text.onnx``).

Commands:
    vendor_artifacts.py lock     regenerate models.lock.json from the Hugging Face API
    vendor_artifacts.py wheels   (re)download the pinned wheels into haos/bg-tts/wheels/
    vendor_artifacts.py check    verify the vendored wheels against the lock

Bumping to a new bgmtts / bgmtts2 release:

    python3 scripts/vendor_artifacts.py lock --dry-run
    python3 scripts/vendor_artifacts.py lock
    python3 scripts/vendor_artifacts.py wheels
    python3 scripts/vendor_artifacts.py check

then bump ``version`` in ``haos/bg-tts/config.yaml`` and follow docs/RELEASING.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ADDON = REPO_ROOT / "haos" / "bg-tts"
LOCK = ADDON / "models.lock.json"
WHEELS = ADDON / "wheels"

sys.path.insert(0, str(ADDON))

from fetch_models import HF_BASE, check, download, sha256_of  # noqa: E402

REPOS = ("monydochev/bgmtts", "monydochev/bgmtts2", "monydochev/bgmtts3")


def model_file(name, repo, used_by, dir=None, mirror_name=None):
    """One pinned model artifact; ``dir`` is its subfolder, ``mirror_name`` its flat-mirror alias."""
    return {"name": name, "repo": repo, "used_by": used_by, "dir": dir, "mirror_name": mirror_name}


# What --model-dir needs, per engine. The flat folder holds one copy of each name;
# stress_small.onnx is byte identical in both repos (bgmtts3 reads it through a symlink
# created by the Dockerfile). bgmtts3's names collide with bgmtts2's, so it gets its
# own "bgmtts3/" subfolder and "bgmtts3-..." mirror names.
MODEL_FILES = (
    model_file("text.int8.onnx", "monydochev/bgmtts", ["bgmtts"]),
    model_file("decoder.int8.onnx", "monydochev/bgmtts", ["bgmtts"]),
    model_file("text.onnx", "monydochev/bgmtts2", ["bgmtts2 (model_size: full)"]),
    model_file("decoder.onnx", "monydochev/bgmtts2", ["bgmtts2 (model_size: full)"]),
    model_file("text.fp16.onnx", "monydochev/bgmtts2", ["bgmtts2 (model_size: small)"]),
    model_file("decoder.mix.onnx", "monydochev/bgmtts2", ["bgmtts2 (model_size: small)"]),
    model_file("stress_small.onnx", "monydochev/bgmtts2", ["bgmtts", "bgmtts2", "bgmtts3"]),
    model_file("text.onnx", "monydochev/bgmtts3", ["bgmtts3 (model_size: full)"],
               dir="bgmtts3", mirror_name="bgmtts3-text.onnx"),
    model_file("prosody.onnx", "monydochev/bgmtts3", ["bgmtts3 (model_size: full)"],
               dir="bgmtts3", mirror_name="bgmtts3-prosody.onnx"),
    model_file("decoder.onnx", "monydochev/bgmtts3", ["bgmtts3 (model_size: full)"],
               dir="bgmtts3", mirror_name="bgmtts3-decoder.onnx"),
    model_file("text.fp16.onnx", "monydochev/bgmtts3", ["bgmtts3 (model_size: small)"],
               dir="bgmtts3", mirror_name="bgmtts3-text.fp16.onnx"),
    model_file("prosody.fp16.onnx", "monydochev/bgmtts3", ["bgmtts3 (model_size: small)"],
               dir="bgmtts3", mirror_name="bgmtts3-prosody.fp16.onnx"),
    model_file("decoder.mix.onnx", "monydochev/bgmtts3", ["bgmtts3 (model_size: small)"],
               dir="bgmtts3", mirror_name="bgmtts3-decoder.mix.onnx"),
    model_file("voices.json", "monydochev/bgmtts3", ["bgmtts3 (voice table)"],
               dir="bgmtts3", mirror_name="bgmtts3-voices.json"),
)


def api(path: str) -> object:
    request = urllib.request.Request(
        f"https://huggingface.co/api{path}", headers={"User-Agent": "bgvoice-vendor/1.0"}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def head_revision(repo: str) -> str:
    """Commit id of the repo's main branch right now."""
    return api(f"/models/{repo}/commits/main?limit=1")[0]["id"]


def tree(repo: str) -> dict[str, dict]:
    """{file name: entry} for a repo; the lfs "oid" is the file's sha256."""
    entries = {entry["path"]: entry for entry in api(f"/models/{repo}/tree/main") if entry["type"] == "file"}
    if len(entries) >= 1000:  # pragma: no cover - the API paginates at 1000
        raise SystemExit(f"{repo} has too many files for this script (pagination needed)")
    return entries


def sha256_url(url: str) -> str:
    """Hash a small file directly — the tree API's 'oid' for non-LFS files is a git sha1."""
    request = urllib.request.Request(url, headers={"User-Agent": "bgvoice-vendor/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        digest = hashlib.sha256()
        for chunk in iter(lambda: response.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def artifact(repo: str, revision: str, entry: dict, **extra: object) -> dict:
    lfs = entry.get("lfs") or {}
    record = {
        "file": entry["path"],
        "repo": repo,
        "revision": revision,
        "sha256": lfs.get("oid") or sha256_url(f"{HF_BASE}/{repo}/resolve/{revision}/{entry['path']}"),
        "bytes": lfs.get("size", entry["size"]),
    }
    record.update({key: value for key, value in extra.items() if value})
    return record


def dump_lock(lock: dict) -> str:
    """JSON with 2-space indent but short string lists inline, like the hand-written lock."""

    def encode(obj: object, level: int) -> str:
        pad = "  " * level
        if isinstance(obj, dict):
            if not obj:
                return "{}"
            items = [
                f"{pad}  {json.dumps(k, ensure_ascii=False)}: {encode(v, level + 1)}"
                for k, v in obj.items()
            ]
            return "{\n" + ",\n".join(items) + f"\n{pad}}}"
        if isinstance(obj, list):
            if not obj:
                return "[]"
            short = all(not isinstance(x, (dict, list)) for x in obj) and sum(len(str(x)) for x in obj) < 72
            if short:
                return "[" + ", ".join(json.dumps(x, ensure_ascii=False) for x in obj) + "]"
            items = [f"{pad}  {encode(x, level + 1)}" for x in obj]
            return "[\n" + ",\n".join(items) + f"\n{pad}]"
        return json.dumps(obj, ensure_ascii=False)

    return encode(lock, 0) + "\n"


def latest_wheel(entries: dict[str, dict]) -> dict:
    wheels = sorted(name for name in entries if name.endswith(".whl"))
    if not wheels:
        raise SystemExit(f"no .whl file found in the repo")
    return entries[wheels[-1]]  # file names carry the version, so the max name is the newest


def build_lock(old: dict) -> dict:
    notes = {(entry["repo"], entry["file"]): entry.get("note") for entry in old.get("models", [])}
    revisions = {repo: head_revision(repo) for repo in REPOS}
    trees = {repo: tree(repo) for repo in REPOS}

    models = []
    for spec in MODEL_FILES:
        name, repo = spec["name"], spec["repo"]
        if name not in trees[repo]:
            raise SystemExit(f"{name} is no longer in {repo}: the repo layout changed, update MODEL_FILES")
        models.append(
            artifact(
                repo,
                revisions[repo],
                trees[repo][name],
                used_by=spec["used_by"],
                dir=spec["dir"],
                mirror_name=spec["mirror_name"],
                note=notes.get((repo, name)),
            )
        )
    models.sort(key=lambda record: (record.get("dir", ""), record["repo"], record["file"]))

    wheels = [artifact(repo, revisions[repo], latest_wheel(trees[repo])) for repo in REPOS]

    new = dict(old)
    new["models"] = models
    new["wheels"] = wheels
    return new


def cmd_lock(args: argparse.Namespace) -> int:
    old = json.loads(LOCK.read_text(encoding="utf-8")) if LOCK.exists() else {}
    new = build_lock(old)
    text = dump_lock(new)

    if args.dry_run:
        print(text)
    else:
        LOCK.write_text(text, encoding="utf-8")
        print(f"wrote {LOCK.relative_to(REPO_ROOT)}")

    total = sum(entry["bytes"] for entry in new["models"])
    for entry in new["models"] + new["wheels"]:
        shown = f"{entry.get('dir', '')}/{entry['file']}" if entry.get("dir") else entry["file"]
        print(f"  {shown:44s} {entry['bytes'] / 1e6:7.1f} MB  {entry['repo']}@{entry['revision'][:8]}")
    print(f"models total {total / 1e6:.0f} MB")
    return 0


def cmd_wheels(_args: argparse.Namespace) -> int:
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    WHEELS.mkdir(parents=True, exist_ok=True)

    for entry in lock["wheels"]:
        target = WHEELS / entry["file"]
        url = f"{HF_BASE}/{entry['repo']}/resolve/{entry['revision']}/{entry['file']}"
        print(f"fetching {entry['file']}")
        download(url, target)
        problem = check(entry, target)
        if problem:
            target.unlink(missing_ok=True)
            raise SystemExit(f"{entry['file']} failed verification: {problem}")
        print(f"  ok {target.relative_to(REPO_ROOT)} sha256={sha256_of(target)[:16]}...")
    return 0


def cmd_check(_args: argparse.Namespace) -> int:
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    failed = False

    for entry in lock["wheels"]:
        problem = check(entry, WHEELS / entry["file"])
        failed |= bool(problem)
        print(f"  {'FAIL' if problem else '  ok'} wheel {entry['file']}{f': {problem}' if problem else ''}")

    total = sum(int(entry["bytes"]) for entry in lock["models"])
    print(f"  models: {len(lock['models'])} files, {total / 1e6:.0f} MB (fetched at image build)")
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    lock_parser = sub.add_parser("lock", help="regenerate models.lock.json from the Hugging Face API")
    lock_parser.add_argument("--dry-run", action="store_true", help="print instead of writing")

    sub.add_parser("wheels", help="download the pinned wheels into haos/bg-tts/wheels/")
    sub.add_parser("check", help="verify the vendored wheels against the lock")

    args = parser.parse_args()
    return {"lock": cmd_lock, "wheels": cmd_wheels, "check": cmd_check}[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
