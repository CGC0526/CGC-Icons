"""Linear-light display simulation for independent-size proof rendering."""

import numpy as np
from PIL import Image

SIZES = (16, 24, 32, 48, 64)
V = np.arange(256, dtype=np.float32) / 255
LINEAR = np.where(V <= 0.04045, V / 12.92, ((V + 0.055) / 1.055) ** 2.4)


def gamma(values):
    v = np.clip(values, 0, 1)
    return np.rint(
        255 * np.where(v <= 0.0031308, 12.92 * v, 1.055 * v ** (1 / 2.4) - 0.055)
    ).astype(np.uint8)


def simulate(im):
    """Premultiply before filtering to avoid color from fully transparent pixels."""
    rgba = np.asarray(im.convert("RGBA"))
    a = rgba[:, :, 3].astype(np.float32) / 255
    planes = [Image.fromarray(LINEAR[rgba[:, :, i]] * a) for i in range(3)]
    planes.append(Image.fromarray(a))
    board = Image.new("RGB", (sum(SIZES) * 2, max(SIZES)), "#888888")
    x = 0
    for n in SIZES:
        ratio = n / max(im.size)
        size = tuple(max(1, round(ratio * k)) for k in im.size)
        scaled = [np.asarray(p.resize(size, Image.Resampling.LANCZOS)) for p in planes]
        opacity = scaled[3].clip(0, 1)[:, :, None]
        ink = np.clip(np.stack(scaled[:3], axis=2), 0, opacity)
        for bg in (248, 28):
            tile = Image.new("RGB", (n, n), (bg,) * 3)
            tile.paste(
                Image.fromarray(gamma(ink + (1 - opacity) * LINEAR[bg])),
                ((n - size[0]) // 2, (n - size[1]) // 2),
            )
            board.paste(tile, (x, (board.height - n) // 2))
            x += n
    return board
