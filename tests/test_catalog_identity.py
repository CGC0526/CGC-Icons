import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from catalog_identity import alias_projection, assign_missing, bootstrap_stable, by_id, check_transition, flag_id, verify_policy

ROOT = "https://raw.githubusercontent.com/CGC0526/CGC-Icons/"
PIN = "a" * 40
P2 = "b" * 40
BASE = ROOT + PIN + "/IconSet/"


def item(n="Example", u=BASE+"Example-LibraryFit.png", brand="Example", identity="app-example"):
    return dict(name=n, url=u, app=brand, icon_id=identity)


def policy(**extra):
    return dict(identity_version=1, search_aliases={}, search_aliases_by_id={},
                stable_links_by_id={}, **extra)


class CatalogIdentityTests(unittest.TestCase):
    def test_bootstrap_uses_stable_suffixed_variant_and_never_reassigns(self):
        row = item()
        row.pop("icon_id")
        self.assertEqual(assign_missing([row]), 1)
        copy_row = copy.deepcopy(row)
        self.assertEqual(row["icon_id"], "app-example")
        row["name"] = "Renamed"; row["url"] = BASE + "different.png"
        self.assertEqual(assign_missing([row]), 0)
        self.assertEqual(row["icon_id"], copy_row["icon_id"])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            by_id([row, copy_row])

    def test_rename_and_replacement_keep_identity_and_search_alias(self):
        old = item()
        new = item("新名", ROOT+P2+"/IconSet/fixed.png")
        y = policy()
        y["search_aliases_by_id"] = {"app-example": ["例子"]}
        check_transition([old], [new], y)
        self.assertEqual(alias_projection([new], y), {"新名": ["例子"]})
        with self.assertRaisesRegex(ValueError, "Permanent"):
            check_transition([new], [dict(new, icon_id="app-wrong")], policy())
        with self.assertRaisesRegex(ValueError, "reuse"):
            check_transition([old], [dict(new, app="Unrelated")], policy())

    def test_same_url_rename_cannot_mint_another_id_but_existing_alias_may_stay(self):
        old = item()
        renamed = item("Another name", identity="app-replaced")
        with self.assertRaisesRegex(ValueError, "must keep"):
            check_transition([old], [renamed], policy())
        check_transition([old, renamed], [renamed], policy())

    def test_proven_stable_relation_requires_a_known_stable_id_and_a_real_pin(self):
        fixed = {"id": "example", "path": "Stable/Icons/example.png",
                 "pinned_url": BASE+"Example-LibraryFit.png", "sha": "c"*40}
        current = item(u=ROOT+P2+"/IconSet/new.png")
        current["layout_review"] = dict(previous_image_url=fixed["pinned_url"])
        matches, proof = bootstrap_stable([current], [], [fixed])
        self.assertEqual(matches, {"app-example": "example"})
        self.assertEqual(proof["app-example"], "previous pin")
        self.assertEqual(bootstrap_stable([item(u=BASE+"unrelated.png")], [], [fixed])[0], {})
        p = policy(); p["stable_links_by_id"] = matches
        verify_policy([current], p, [], [fixed])
        with self.assertRaisesRegex(ValueError, "Unknown"):
            verify_policy([current], p, [], [])

    def test_flag_id_independent_of_display_language(self):
        flag = dict(url=BASE+"GB-ENG.png", name="英格兰")
        self.assertEqual(flag_id(flag), "flag-gb-eng")
        self.assertEqual(flag_id(dict(flag, name="England")), "flag-gb-eng")


if __name__ == "__main__":
    unittest.main()
