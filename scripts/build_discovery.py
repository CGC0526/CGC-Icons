"""Offline visual neighbours and Mandarin search hints from a verified CGC build."""

import argparse, hashlib, json, os, re
from importlib.metadata import version
from io import BytesIO
from pathlib import Path
import numpy as np
from PIL import Image, __version__ as PIL_VERSION

if __package__:
    from .cgc.derivative_cache import DerivativeCache
else:
    from cgc.derivative_cache import DerivativeCache

ROOT = Path(__file__).resolve().parents[1]
MODEL = "bbbb4c51a55a53905af1daec995ca1aae355046f8839bb8c9f5ce9271394bc40"


def build(folder, model, cache_dir=None):
    from pypinyin import lazy_pinyin

    model_sha = hashlib.sha256(model.read_bytes()).hexdigest()
    if model_sha != MODEL:
        raise ValueError("Unexpected model")
    cache = DerivativeCache(
        cache_dir,
        f"cgc-discovery-v1:{model_sha}:224-lanczos-rgba:28-248:float32:"
        f"{PIL_VERSION}:{np.__version__}:{version('ai-edge-litert')}",
    )
    net = None

    def render(raw):
        nonlocal net
        if net is None:
            from ai_edge_litert.interpreter import Interpreter
            net = Interpreter(model_path=str(model), num_threads=1)
            net.allocate_tensors()
        src = net.get_input_details()[0]["index"]
        dst = net.get_output_details()[0]["index"]
        with Image.open(BytesIO(raw)) as im:
            icon = im.convert("RGBA").resize((224, 224), Image.Resampling.LANCZOS)
        features = []
        for bg in (28, 248):
            tile = Image.new("RGB", icon.size, (bg,) * 3)
            tile.paste(icon, mask=icon.getchannel("A"))
            net.set_tensor(src, (np.asarray(tile, dtype=np.float32) / 127.5 - 1)[None])
            net.invoke()
            v = net.get_tensor(dst).reshape(-1)
            features.append(v / np.linalg.norm(v))
        return np.asarray(np.concatenate(features) / np.sqrt(2), dtype="<f4").tobytes()

    def valid_vector(raw):
        return len(raw) == 2048 * 4 and np.isfinite(np.frombuffer(raw, dtype="<f4")).all()

    memo = {}
    records = json.loads((folder / "registry.json").read_bytes())
    ids = sorted(k for k in records if not k.startswith("stable/"))
    names = {}
    vectors = []
    images = []
    for uid in ids:
        r = records[uid]
        name = r["geography"].get("zh") or r["name"].split(" · ")[0]
        han = "".join(re.findall("[一-鿿]+", name))
        if han:
            syll = lazy_pinyin(han)
            names[uid] = ["".join(syll), "".join(x[0] for x in syll)]
        h = r["sha256"]
        # Read and verify each distinct published object, even on a cache hit.
        if not re.fullmatch(r"[a-f0-9]{64}", h):
            raise ValueError(uid)
        if h not in memo:
            raw = (folder / "objects" / (h + ".png")).read_bytes()
            if hashlib.sha256(raw).hexdigest() != h:
                raise ValueError(uid)
            payload = cache.get(h, lambda: render(raw), valid_vector)
            if not valid_vector(payload):
                raise ValueError("Invalid embedding")
            memo[h] = np.frombuffer(payload, dtype="<f4")
        vectors.append(memo[h])
        images.append(h)
    a = np.array(vectors, dtype=np.float32)
    if not np.isfinite(a).all():
        raise ValueError("Invalid embedding")
    scores = a @ a.T
    groups = [(r["geography"].get("kind") or "app") for r in map(records.get, ids)]
    near = []
    for i, key in enumerate(ids):
        chosen = []
        seen = {images[i]}
        for j in np.argsort(-scores[i], kind="stable"):
            if groups[i] != groups[j] or images[j] in seen:
                continue
            seen.add(images[j])
            chosen.append(int(j))
            if len(chosen) == 6:
                break
        near.append(chosen)
    data = dict(
        version=1,
        ids=ids,
        near=near,
        py=[names.get(k) for k in ids],
        pins=[records[k]["url"].removeprefix("https://raw.githubusercontent.com/CGC0526/CGC-Icons/")
              for k in ids],
    )
    (ROOT / "docs/discovery.json").write_text(
        json.dumps(data, separators=(",", ":")) + "\n"
    )
    print(len(ids), len(names), a.shape, f"derivatives: {cache.hits} reused, {cache.misses} built")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("--cache", type=Path, default=os.environ.get("CGC_DERIVATIVE_CACHE"))
    args = parser.parse_args()
    build(args.release, args.model, args.cache)
