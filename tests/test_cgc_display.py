import unittest
import numpy as np
from PIL import Image
from scripts.cgc.display import simulate, gamma, LINEAR
from scripts.cgc.optics import pair_score, silhouette


class DisplayProof(unittest.TestCase):
    def test_srgb_roundtrip(self):
        np.testing.assert_array_equal(gamma(LINEAR), np.arange(256))

    def test_zero_alpha_does_not_bleed(self):
        a = Image.new("RGBA", (128, 128), (255, 0, 0, 0))
        b = Image.new("RGBA", (128, 128), (0, 0, 255, 0))
        for im in (a, b):
            im.paste((135, 165, 90, 255), (24, 24, 104, 104))
        self.assertEqual(simulate(a).tobytes(), simulate(b).tobytes())
        self.assertEqual(simulate(a).size, (368, 64))

    def test_linear_light_midpoint(self):
        sample = simulate(Image.new("RGBA", (64, 64), (255, 255, 255, 128)))
        self.assertTrue(187 <= sample.getpixel((24, 32))[0] <= 191)

    def test_silhouette_distinguishes_faint_pixels(self):
        im = Image.new("RGBA", (100, 100))
        im.paste("black", (20, 20, 80, 80))
        im.putpixel((0, 0), (0, 0, 0, 8))
        result = silhouette(im)
        self.assertEqual(result["faintOutside"], 1)
        self.assertEqual(result["offset"], [0, 0])
        self.assertFalse(result["touchesEdge"])

    def test_no_unsigned_wrap_in_color_difference(self):
        left = np.zeros((8, 8, 3), dtype=np.uint8)
        right = np.full_like(left, 255)
        self.assertEqual(pair_score(left, right), (1, 1))
        self.assertEqual(pair_score(left, left), (0, 0))
