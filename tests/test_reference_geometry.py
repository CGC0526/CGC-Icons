from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from reference_geometry import apple_original_geometry, require_reference_geometry


class ReferenceGeometryChecks(unittest.TestCase):
    def test_apple_publisher_is_protected_across_sections(self):
        row={"name":"A","catalog_section":"办公","store_reference":{"developer":"Apple Inc."}}
        self.assertTrue(apple_original_geometry(row))
        require_reference_geometry([row])
        row["motif_fit"]={"scale":1.03}
        with self.assertRaisesRegex(ValueError,"reference scale"):
            require_reference_geometry([row])

    def test_nested_frames_and_generic_tiles_follow_different_rules(self):
        row={"name":"A","parallel_frame_reference":"immutable-source.png"}
        require_reference_geometry([row,{"name":"B","motif_fit":{"scale":.98},"corner_box":[24,24,488,488]}])
        with self.assertRaisesRegex(ValueError,"perimeter"):
            require_reference_geometry([dict(row,corner_box=[24,24,488,488])])


    def test_transparent_apple_variant_keeps_optical_fit_available(self):
        row={"name":"Files · 透明","brand_family":"Apple","style":"transparent-dual",
             "motif_fit":{"scale":1.05}}
        self.assertFalse(apple_original_geometry(row))
        require_reference_geometry([row])
