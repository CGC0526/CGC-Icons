import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from catalog_identity import FLAG_ROOT, regional_png_size
from check_release_links import dimensions


class FlagOriginalDimensionsTests(unittest.TestCase):
    def test_only_exact_original_reference_directory_allows_native_size(self):
        path=FLAG_ROOT+"Regional/QureOriginal/US.png"
        self.assertEqual(regional_png_size(path),(144,144))
        self.assertEqual(regional_png_size(FLAG_ROOT+"Flags/Official/US.png"),(288,288))
        self.assertEqual(regional_png_size(FLAG_ROOT+"Regional/QureOriginal/map-us.png"),(288,288))
        self.assertEqual(dimensions({"url":"https://raw.githubusercontent.com/CGC0526/CGC-Icons/"+("a"*40)+"/"+path},"旗帜"),(144,144))


if __name__=="__main__":
    unittest.main()
