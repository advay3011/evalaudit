"""The freeze: nothing that affects the new-case test may change until that test is done.

    .venv/bin/python -m loop.freeze           check that nothing changed. Free
    .venv/bin/python -m loop.freeze --save    make freeze.json. Only once, before any new case is written

A fingerprint is a short code made from a folder's files. If one letter in one
file changes, the fingerprint changes too.
"""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
FREEZE = PROJECT / "freeze.json"
FOLDERS = ("refund_agent", "evalaudit", "scoring", "baseline", "harness", "fake-store")
FILES = ("eval-dataset/golden-dataset.jsonl",)
MODELS = {
    "refund agent (MODEL_ID)": "us.anthropic.claude-haiku-4-5-20251001-v1:0",
    "rule 6 reader (CLAIM_MODEL_ID not set)": "us.anthropic.claude-haiku-4-5-20251001-v1:0",
    "AI judge (JUDGE_MODEL_ID)": "us.anthropic.claude-sonnet-4-6",
}


def git(*arguments):
    return subprocess.run(["git", *arguments], cwd=PROJECT, capture_output=True, check=True).stdout


def fingerprint(files):
    """files is {name: its bytes}."""
    parts = [f"{name} {hashlib.sha256(content).hexdigest()}" for name, content in sorted(files.items())]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:16]


def files_now(name):
    path = PROJECT / name
    found = [path] if path.is_file() else [
        file for file in path.rglob("*") if file.is_file() and "__pycache__" not in file.parts and file.name[0] != "."]
    return {str(file.relative_to(PROJECT)): file.read_bytes() for file in found}


def files_at(tag, folder):
    names = git("ls-tree", "-r", "--name-only", tag, f"{folder}/").decode().split("\n")
    return {name: git("show", f"{tag}:{name}") for name in names if name and Path(name).name[0] != "."}


def fingerprints():
    return {**{f"refund_agent at {tag}": fingerprint(files_at(tag, "refund_agent")) for tag in ("v1", "v2")},
            **{name: fingerprint(files_now(name)) for name in (*FOLDERS, *FILES)}}


def changed(saved):
    now = fingerprints()
    return [name for name in saved["fingerprints"] if saved["fingerprints"][name] != now.get(name)]


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Check the freeze.")
    parser.add_argument("--save", action="store_true", help="make freeze.json, once")
    if parser.parse_args(arguments).save:
        if FREEZE.exists():
            parser.error("freeze.json already exists. A second freeze would hide a change")
        if git("status", "--porcelain", "--", *FOLDERS, *FILES).strip():
            parser.error("there are changes that are not saved in Git yet")
        FREEZE.write_text(json.dumps({"commit": git("rev-parse", "HEAD").decode().strip(), "models": MODELS,
                                      "fingerprints": fingerprints()}, indent=2) + "\n", encoding="utf-8")
    saved = json.loads(FREEZE.read_text(encoding="utf-8"))
    different = changed(saved)
    print(f"Frozen at commit {saved['commit'][:7]}\n")
    for name, code in saved["fingerprints"].items():
        print(f"  {name:36}{code}  {'CHANGED' if name in different else 'same'}")
    print("\nAI models")
    for name, model in saved["models"].items():
        print(f"  {name:40}{model}")
    print(f"\nCHANGED: {', '.join(different)}" if different else "\nNothing has changed.")


if __name__ == "__main__":
    main()
