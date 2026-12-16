"""CGC user-approved Apple-style reference contour; four tangent-continuous quartic corners."""
from functools import lru_cache
from PIL import Image, ImageDraw

PROFILE = "CGC-Continuous-Corner-v1"
STENCIL_PROFILE = "CGC-Continuous-Corner-Stencil-v1"
LEGACY_CANONICAL_BOX = (24, 24, 488, 488)
CANONICAL_BOX = (16, 16, 496, 496)
# Fitted to the final white ChatGPT reference plate, not a system API or Apple's official mask.
# Upper left curve: (0,L), (0,H), (0,0), (H,0), (L,0).
L, H = .3306, .2176


@lru_cache(maxsize=64)
def tile_bytes(width, height):
    scale = 4
    w, h = width * scale, height * scale
    curve = []
    for i in range(181):
        t = i / 180
        u = 1 - t
        curve.append(((4 * H * u * t ** 3 + L * t ** 4) * (w - 1),
                      (4 * H * t * u ** 3 + L * u ** 4) * (h - 1)))
    outline = (curve + [(w - 1 - x, y) for x, y in reversed(curve)]
               + [(w - 1 - x, h - 1 - y) for x, y in curve]
               + [(x, h - 1 - y) for x, y in reversed(curve)])
    plane = Image.new("L", (w, h))
    ImageDraw.Draw(plane).polygon(outline, fill=255)
    return plane.resize((width, height), Image.Resampling.LANCZOS).point(
        lambda a: 0 if a <= 3 else 255 if a >= 252 else a).tobytes()


def mask(size, box):
    x, y, xx, yy = box
    if not (0 <= x < xx <= size[0] and 0 <= y < yy <= size[1]
            and min(xx-x, yy-y) >= 16
            and abs((xx-x) - (yy-y)) <= max(3, min(xx-x, yy-y) * .02)):
        raise ValueError("Continuous mask requires a nearly square, valid plate box")
    tile = Image.frombytes("L", (xx-x, yy-y), tile_bytes(xx-x, yy-y))
    result = Image.new("L", size)
    result.paste(tile, (x, y))
    return result

def patches(box):
    """Four small exterior elbow patches; no central/side artwork is edited."""
    x, y, xx, yy = box
    dx, dy = round(.34 * (xx-x)), round(.34 * (yy-y))
    return ((x,y,x+dx,y+dy), (xx-dx,y,xx,y+dy),
            (x,yy-dy,x+dx,yy), (xx-dx,yy-dy,xx,yy))
