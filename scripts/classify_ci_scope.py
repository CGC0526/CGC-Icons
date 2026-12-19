#!/usr/bin/env python3
"""Fail closed to the full release checks unless only explanatory notes change."""
import re
import subprocess
import sys

ALLOWED = {b"CHANGELOG.md", b"docs/HISTORY.md"}
SHA = re.compile(r"[0-9a-f]{40}")


def classify(diff):
    parts = diff.split(b"\0")
    if not diff or parts[-1] != b"" or len(parts) % 2 != 1:
        return "full"
    for meta, path in zip(parts[:-1:2], parts[1::2]):
        fields = meta.split()
        if path not in ALLOWED or len(fields) != 5 or not meta.startswith(b":"):
            return "full"
        old_mode, new_mode, _, _, status = fields
        if new_mode != b"100644" or (old_mode, status) not in {
            (b":100644", b"M"), (b":000000", b"A")
        }:
            return "full"
    return "notes"


def scope(event, base, head="HEAD"):
    if event not in {"pull_request", "push"} or not SHA.fullmatch(base) or base == "0" * 40:
        return "full"
    try:
        subprocess.run(["git", "merge-base", "--is-ancestor", base, head], check=True)
        diff = subprocess.check_output(["git", "diff", "--raw", "--no-renames", "-z", base, head, "--"])
        return classify(diff)
    except (OSError, subprocess.CalledProcessError):
        return "full"


if __name__ == "__main__":
    print(scope(*sys.argv[1:]) if len(sys.argv) == 3 else "full")
