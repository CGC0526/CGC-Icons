import hashlib
from importlib import import_module
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import ModuleType
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
from cgc.derivative_cache import DerivativeCache


class DerivativeFixtures(unittest.TestCase):
    def test_hit_content_change_recipe_change_and_corruption(self):
        with TemporaryDirectory() as tmp:
            one = hashlib.sha256(b"one").hexdigest()
            two = hashlib.sha256(b"two").hexdigest()
            cache = DerivativeCache(tmp, "old model")
            self.assertEqual(cache.get(one, lambda: b"first"), b"first")
            self.assertEqual(cache.get(two, lambda: b"second"), b"second")
            again = DerivativeCache(tmp, "old model")
            self.assertEqual(again.get(one, lambda: self.fail("unexpected redraw")), b"first")
            self.assertEqual(again.hits, 1)
            replacement = DerivativeCache(tmp, "new model")
            self.assertEqual(replacement.get(one, lambda: b"third"), b"third")
            self.assertEqual(replacement.hits, 0)
            damaged = again.directory / one[:2] / one[2:]
            damaged.write_bytes(b"damaged")
            self.assertEqual(again.get(one, lambda: b"rebuilt"), b"rebuilt")

    def test_embedding_only_recomputes_new_content_and_keeps_full_ranking(self):
        discovery = import_module("build_discovery")
        invoked = []

        class Net:
            def __init__(self, **_): pass
            def allocate_tensors(self): pass
            def get_input_details(self): return [{"index": 0}]
            def get_output_details(self): return [{"index": 1}]
            def set_tensor(self, _, x): self.x = x
            def invoke(self): invoked.append(1)
            def get_tensor(self, _):
                return np.resize(self.x[0, 0, 0] + 1.1, 1024).astype(np.float32)

        interpreter = ModuleType("ai_edge_litert.interpreter")
        interpreter.Interpreter = Net
        pinyin = ModuleType("pypinyin")
        pinyin.lazy_pinyin = lambda s: list(s)
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "objects").mkdir()
            (p / "docs").mkdir()
            model = p / "model"
            model.write_bytes(b"pinned model fixture")
            rows = {}
            repo = "https://raw.githubusercontent.com/CGC0526/CGC-Icons"

            def add(key, rgb):
                data = BytesIO()
                Image.new("RGB", (8, 8), rgb).save(data, "PNG")
                png = data.getvalue()
                digest = hashlib.sha256(png).hexdigest()
                (p / "objects" / (digest + ".png")).write_bytes(png)
                rows[key] = {"name": key, "geography": {}, "sha256": digest,
                             "url": repo + "/" + "a" * 40 + "/" + key + ".png"}
                (p / "registry.json").write_text(json.dumps(rows))

            with (patch.dict(sys.modules, {"ai_edge_litert.interpreter": interpreter,
                                           "pypinyin": pinyin}),
                  patch.object(discovery, "MODEL", hashlib.sha256(model.read_bytes()).hexdigest()),
                  patch.object(discovery, "ROOT", p), patch.object(discovery, "version", return_value="fake")):
                add("a", (255, 0, 0))
                add("b", (255, 0, 0))  # different identity, same bytes
                add("c", (0, 255, 0))
                discovery.build(p, model, p / "cache")
                self.assertEqual(len(invoked), 4)
                old = (p / "docs" / "discovery.json").read_bytes()
                discovery.build(p, model, p / "cache")
                self.assertEqual(len(invoked), 4)
                self.assertEqual((p / "docs" / "discovery.json").read_bytes(), old)
                add("b", (0, 0, 255))
                discovery.build(p, model, p / "cache")
                self.assertEqual(len(invoked), 6)
                updated = (p / "docs" / "discovery.json").read_bytes()
                discovery.build(p, model)
                self.assertEqual(len(invoked), 12)
                self.assertEqual((p / "docs" / "discovery.json").read_bytes(), updated)
                changed_sha = rows["b"]["sha256"]
                (p / "objects" / (changed_sha + ".png")).write_bytes(b"broken original")
                with self.assertRaisesRegex(ValueError, "b"):
                    discovery.build(p, model, p / "cache")


if __name__ == "__main__":
    unittest.main()
