"""Read-only optical measurements. Results are review cues, never removal rules."""

from io import BytesIO
import numpy as np
from PIL import Image, ImageOps
from .registry import digest
from .optics import silhouette
from .contrast import BACKGROUNDS, SIZES, visibility, classify


def inspect(raw):
    with Image.open(BytesIO(raw)) as src:
        if src.format != "PNG" or getattr(src, "n_frames", 1) != 1:
            raise ValueError("Expected a static PNG")
        im = src.convert("RGBA")
    if not im.getbbox():
        raise ValueError("Empty image")
    out = dict(
        size=im.size,
        silhouette=silhouette(im),
        bounds=im.getbbox(),
        pixels=digest(str(im.size).encode() + im.tobytes()),
    )
    tiles = []
    cues = []
    samples = {}
    for n in (16, 24, 32, 48, 64):
        thumb = ImageOps.pad(im, (n, n), method=Image.Resampling.LANCZOS)
        for label, bg in BACKGROUNDS.items():
            tile = Image.new("RGB", thumb.size, (bg,) * 3)
            tile.paste(thumb, mask=thumb.getchannel("A"))
            tiles.append(tile)
            if n in SIZES:
                samples[f"{label}{n}"] = visibility(tile, bg)
            rgb = np.asarray(tile, dtype=np.float32) / 255
            linear = np.where(
                rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4
            )
            base = ((bg / 255 + 0.055) / 1.055) ** 2.4
            weight = np.sqrt(((linear - base) ** 2).mean(2))
            mass = float(weight.sum())
            axis = (np.arange(n) + 0.5) / n - 0.5
            center = [
                round(float(weight.sum(i) @ axis / max(mass, 1e-9)), 4) for i in (0, 1)
            ]
            edge = sum(float(np.abs(np.diff(weight, axis=i)).mean()) for i in (0, 1))
            out[f"{label}{n}"] = [round(mass / n**2, 5), *center, round(edge, 5)]
            if mass / n**2 < 0.018:
                cues.append(label + "-low")
            if mass and max(map(abs, center)) > 0.12:
                cues.append(label + "-offset")
    small = tiles[4].convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    out["dhash"] = (
        np.packbits(np.diff(np.asarray(small, dtype=int), axis=1) > 0).tobytes().hex()
    )
    out["visibility"] = samples
    out["contrastRisk"] = classify(samples)
    out["review"] = sorted(set(cues))
    strip = Image.new("RGB", (368, 64), "#888888")
    x = 0
    for tile in tiles:
        strip.paste(tile, (x, (64 - tile.height) // 2))
        x += tile.width
    return out, strip
