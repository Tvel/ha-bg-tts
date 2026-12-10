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

REPOS = ("monydochev/bgmtts", "monydochev/bgmtts2")

# (file, repo to take it from, who needs it) — the flat --model-dir folder holds one
# copy of each; stress_small.onnx is byte identical in both repos.
MODEL_FILES = (
    ("text.int8.onnx", "monydochev/bgmtts", ["bgmtts"]),
    ("decoder.int8.onnx", "monydochev/bgmtts", ["bgmtts"]),
    ("text.onnx", "monydochev/bgmtts2", ["bgmtts2 (model_size: full)"]),
    ("decoder.onnx", "monydochev/bgmtts2", ["bgmtts2 (model_size: full)"]),
    ("text.fp16.onnx", "monydochev/bgmtts2", ["bgmtts2 (model_size: small)"]),
    ("decoder.mix.onnx", "monydochev/bgmtts2", ["bgmtts2 (model_size: small)"]),
    ("stress_small.onnx", "monydochev/bgmtts2", ["bgmtts", "bgmtts2"]),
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


def artifact(repo: str, revision: str, entry: dict, **extra: object) -> dict:
    lfs = entry.get("lfs") or {}
    record = {
        "file": entry["path"],
        "repo": repo,
        "revision": revision,
        "sha256": lfs.get("oid") or entry["oid"],
        "bytes": lfs.get("size", entry["size"]),
    }
    record.update({key: value for key, value in extra.items() if value})
    return record


def latest_wheel(entries: dict[str, dict]) -> dict:
    wheels = sorted(name for name in entries if name.endswith(".whl"))
    if not wheels:
        raise SystemExit(f"no .whl file found in the repo")
    return entries[wheels[-1]]  # file names carry the version, so the max name is the newest


def build_lock(old: dict) -> dict:
    notes = {entry["file"]: entry.get("note") for entry in old.get("models", [])}
    revisions = {repo: head_revision(repo) for repo in REPOS}
    trees = {repo: tree(repo) for repo in REPOS}

    models = []
    for name, repo, used_by in MODEL_FILES:
        if name not in trees[repo]:
            raise SystemExit(f"{name} is no longer in {repo}: the repo layout changed, update MODEL_FILES")
        models.append(artifact(repo, revisions[repo], trees[repo][name], used_by=used_by, note=notes.get(name)))
    models.sort(key=lambda record: (record["repo"], record["file"]))

    wheels = [artifact(repo, revisions[repo], latest_wheel(trees[repo])) for repo in REPOS]

    new = dict(old)
    new["models"] = models
    new["wheels"] = wheels
    return new


def cmd_lock(args: argparse.Namespace) -> int:
    old = json.loads(LOCK.read_text(encoding="utf-8")) if LOCK.exists() else {}
    new = build_lock(old)
    text = json.dumps(new, indent=2, ensure_ascii=False) + "\n"

    if args.dry_run:
        print(text)
    else:
        LOCK.write_text(text, encoding="utf-8")
        print(f"wrote {LOCK.relative_to(REPO_ROOT)}")

    total = sum(entry["bytes"] for entry in new["models"])
    for entry in new["models"] + new["wheels"]:
        print(f"  {entry['file']:34s} {entry['bytes'] / 1e6:7.1f} MB  {entry['repo']}@{entry['revision'][:8]}")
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
