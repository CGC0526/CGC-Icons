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

    def test_google_microsoft_and_github_plates_keep_native_registration(self):
        for fields in (
            {"catalog_section": "Google"},
            {"brand_family": "Microsoft", "style": "built-in-appearance"},
            {"store_reference": {"developer": "Google LLC"}},
            {"store_reference": {"developer": "Microsoft Corporation"}},
        ):
            row = {"name": "Same-version plate", "motif_fit": {"scale": 1.04}, **fields}
            with self.assertRaisesRegex(ValueError, "reference scale"):
                require_reference_geometry([row])
            require_reference_geometry([dict(row, style="transparent-dual")])

    def test_unframed_exception_is_bound_to_the_reviewed_immutable_image(self):
        raw = "https://raw.githubusercontent.com/CGC0526/CGC-Icons/"
        reviewed = raw + "a"*40 + "/Icons/Standalone.png"
        row = {"name": "Standalone mark", "brand_family": "Microsoft",
               "motif_fit": {"scale": 1.03}, "url": reviewed, "unframed_reference_image": reviewed}
        require_reference_geometry([row])
        for changed in (dict(row, url=reviewed.replace("a"*40, "b"*40)),
                        dict(row, corner_box=[24,24,488,488])):
            with self.assertRaisesRegex(ValueError, "reference scale"):
                require_reference_geometry([changed])
