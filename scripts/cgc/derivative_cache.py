"""Optional persistent cache for reproducible derivatives of verified image bytes."""
import hashlib
import os
from pathlib import Path
import re
import tempfile


class DerivativeCache:
    def __init__(self, directory, recipe):
        self.directory = (Path(directory) / hashlib.sha256(recipe.encode()).hexdigest()
                          if directory is not None else None)
        self.hits = self.misses = 0

    def get(self, source_sha, compute, validate=None):
        """Return bytes. Cache damage is a miss; source must be verified upstream."""
        if not re.fullmatch(r"[a-f0-9]{64}", source_sha):
            raise ValueError("Invalid derivative source checksum")
        if self.directory is None:
            self.misses += 1
            return compute()
        path = self.directory / source_sha[:2] / source_sha[2:]
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            raw = b""
        if len(raw) > 32 and hashlib.sha256(raw[32:]).digest() == raw[:32]:
            data = raw[32:]
            if validate is None or validate(data):
                self.hits += 1
                return data
        data = compute()
        if validate is not None and not validate(data):
            raise ValueError("Invalid generated derivative")
        self.misses += 1
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, scratch = tempfile.mkstemp(dir=path.parent, prefix=".cache-")
        try:
            with os.fdopen(fd, "wb") as out:
                out.write(hashlib.sha256(data).digest())
                out.write(data)
            os.replace(scratch, path)
        finally:
            Path(scratch).unlink(missing_ok=True)
        return data

