#!/usr/bin/env python3
"""Validate the append-only public artwork history of stable icons."""
import argparse
from datetime import date
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit

FILE = "Stable/Provenance.json"
INDEX = "Stable/Index.json"
SHA = re.compile(r"[0-9a-f]{40}")
ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
KINDS = {"official", "third-party", "screenshot-reconstruction",
         "repository-original", "flag-adaptation", "legacy-unverified"}
FIELDS = {"artifact_sha", "kind", "reference", "note", "date", "previous_sha"}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def from_git(ref, path):
    if not SHA.fullmatch(ref):
        raise ValueError("base reference must be a complete commit SHA")
    return subprocess.check_output(["git", "show", f"{ref}:{path}"])


def icon_index(document):
    rows = document["icons"]
    result = {}
    for row in rows:
        key = row["id"]
        if not ID.fullmatch(key) or key in result or row["path"] != f"Stable/Icons/{key}.png":
            raise ValueError(f"invalid or duplicate stable icon path for {key}")
        if not SHA.fullmatch(row["sha"]):
            raise ValueError(f"invalid stable image checksum for {key}")
        result[key] = row
    return result


def validate(records, index):
    if set(records) != set(index):
        raise ValueError("provenance history must cover exactly the stable icon IDs")
    for key, history in records.items():
        if not isinstance(history, list) or not history:
            raise ValueError(f"{key}: no provenance history")
        prev = None
        prev_date = ""
        for row in history:
            if not isinstance(row, dict) or set(row) != FIELDS:
                raise ValueError(f"{key}: unexpected provenance fields")
            artifact, kind, ref, note, recorded, previous = (
                row[k] for k in ("artifact_sha", "kind", "reference", "note", "date", "previous_sha")
            )
            if not SHA.fullmatch(artifact) or previous != prev or artifact == prev:
                raise ValueError(f"{key}: broken image history chain")
            if kind not in KINDS or not isinstance(note, str) or not 8 <= len(note.strip()) <= 400:
                raise ValueError(f"{key}: provide a source type and meaningful processing note")
            if date.fromisoformat(recorded).isoformat() != recorded or recorded < prev_date:
                raise ValueError(f"{key}: invalid or out-of-order date")
            if kind == "screenshot-reconstruction" and ref is not None:
                raise ValueError(f"{key}: do not publish screenshot links or attachment IDs")
            if kind in {"official", "third-party"} and not ref:
                raise ValueError(f"{key}: include the public source reference")
            if ref is not None:
                u = urlsplit(ref)
                if (u.scheme != "https" or not u.hostname or "." not in u.hostname
                    or u.username is not None or u.password is not None
                    or u.port is not None or u.query or u.fragment or any(c.isspace() for c in ref)):
                    raise ValueError(f"{key}: use a clean public HTTPS reference without credentials")
            prev, prev_date = artifact, recorded
        if prev != index[key]["sha"]:
            raise ValueError(f"{key}: append a provenance entry for the current image")


def validate_base(base, records, index, old_records, old_index):
    if base and old_records is None:
        if len(index) != len(old_index) or any(
            key not in old_index or record["sha"] != old_index[key]["sha"]
            for key, record in index.items()
        ) or any(len(history) != 1 for history in records.values()):
            raise ValueError("the initial provenance baseline must not change icons")
        return
    if old_records is None:
        return
    for key, old in old_records.items():
        current = records.get(key, [])
        if current[:len(old)] != old:
            raise ValueError(f"{key}: existing provenance history is append-only")
        changed = index[key]["sha"] != old_index[key]["sha"]
        if len(current) != len(old) + int(changed):
            raise ValueError(f"{key}: append exactly one entry per changed image")
        if (changed and current[-1]["kind"] == "legacy-unverified"
                and not any((row["artifact_sha"], row["kind"], row["reference"])
                            == (current[-1]["artifact_sha"], current[-1]["kind"], current[-1]["reference"])
                            for row in old)):
            raise ValueError(f"{key}: a new edit needs a known source; do not redraw from an unverified export")
    for key in records.keys() - old_records.keys():
        if len(records[key]) != 1 or records[key][-1]["kind"] == "legacy-unverified":
            raise ValueError(f"{key}: a new image needs one verified source record")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-ref", help="full PR base SHA; also enforce append-only updates")
    args = parser.parse_args()
    try:
        document = read(FILE)
        if document["version"] != 1:
            raise ValueError("unknown provenance schema")
        index = icon_index(read(INDEX))
        records = document["icons"]
        validate(records, index)
        if args.base_ref:
            base_index = icon_index(json.loads(from_git(args.base_ref, INDEX)))
            # An exact tree lookup distinguishes missing baseline file from a fetch failure.
            exists = subprocess.check_output(
                ["git", "ls-tree", args.base_ref, "--", FILE], text=True
            ).strip()
            base = json.loads(from_git(args.base_ref, FILE))["icons"] if exists else None
            validate_base(args.base_ref, records, index, base, base_index)
        print(f"{len(index)} stable icons have provenance records")
    except (ValueError, OSError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        sys.exit(f"Provenance error: {error}")


if __name__ == "__main__":
    main()
