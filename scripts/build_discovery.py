"""Offline visual neighbours and Mandarin search hints from a verified CGC build."""

import hashlib, json, re, sys
from pathlib import Path
import numpy as np
from PIL import Image
from pypinyin import lazy_pinyin
from ai_edge_litert.interpreter import Interpreter

ROOT = Path(__file__).resolve().parents[1]
MODEL = "bbbb4c51a55a53905af1daec995ca1aae355046f8839bb8c9f5ce9271394bc40"


def build(folder, model):
    if hashlib.sha256(model.read_bytes()).hexdigest() != MODEL:
        raise ValueError("Unexpected model")
    net = Interpreter(model_path=str(model), num_threads=1)
    net.allocate_tensors()
    src = net.get_input_details()[0]["index"]
    dst = net.get_output_details()[0]["index"]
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
        file = folder / "objects" / (r["sha256"] + ".png")
        if hashlib.sha256(file.read_bytes()).hexdigest() != r["sha256"]:
            raise ValueError(uid)
        with Image.open(file) as im:
            icon = im.convert("RGBA").resize((224, 224), Image.Resampling.LANCZOS)
        features = []
        for bg in (28, 248):
            tile = Image.new("RGB", icon.size, (bg,) * 3)
            tile.paste(icon, mask=icon.getchannel("A"))
            net.set_tensor(src, (np.asarray(tile, dtype=np.float32) / 127.5 - 1)[None])
            net.invoke()
            v = net.get_tensor(dst).reshape(-1)
            features.append(v / np.linalg.norm(v))
        vectors.append(np.concatenate(features) / np.sqrt(2))
        images.append(r["sha256"])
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
        pins=[records[k]["url"].split("/")[5][:12] for k in ids],
    )
    (ROOT / "docs/discovery.json").write_text(
        json.dumps(data, separators=(",", ":")) + "\n"
    )
    print(len(ids), len(names), a.shape)


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
