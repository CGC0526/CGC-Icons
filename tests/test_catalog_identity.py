import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from catalog_identity import (
    FLAG_ROOT, alias_projection, assign_missing, bootstrap_stable, by_id,
    check_regional_transition, check_transition, regional_ids, verify_policy,
)

ROOT = "https://raw.githubusercontent.com/CGC0526/CGC-Icons/"
PIN = "a" * 40
P2 = "b" * 40
BASE = ROOT + PIN + "/IconSet/"


def item(n="Example", u=BASE+"Example-LibraryFit.png", brand="Example", identity="app-example"):
    return dict(name=n, url=u, app=brand, icon_id=identity)


def policy(**extra):
    return dict(dict(identity_version=1, search_aliases={}, search_aliases_by_id={},
                     stable_links_by_id={}, regional_assets_by_id={}), **extra)


def region(path="Flags/GB-ENG.png", name="英格兰", pin=PIN):
    return dict(name=name, url=ROOT + pin + "/" + FLAG_ROOT + path)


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

    def test_regional_migration_preserves_existing_id(self):
        row = region()
        fixture = policy(regional_assets_by_id={"flag-gb-eng": "Flags/GB-ENG.png"})
        check_regional_transition([row], {}, [row], fixture)
        self.assertEqual(regional_ids([row], fixture), {"Flags/GB-ENG.png": "flag-gb-eng"})

    def test_regional_id_survives_name_file_and_revision_changes(self):
        original, changed = region(), region("Flags/England-v2.png", "England", P2)
        before = policy(regional_assets_by_id={"flag-gb-eng": "Flags/GB-ENG.png"})
        after = policy(regional_assets_by_id={"flag-gb-eng": "Flags/England-v2.png"})
        check_regional_transition([original], before, [changed], after)
        self.assertEqual(regional_ids([changed], after), {"Flags/England-v2.png": "flag-gb-eng"})
        self.assertEqual(regional_ids([region(pin=P2)], before), regional_ids([original], before))

    def test_regional_ids_fail_on_missing_stale_or_duplicate_bindings(self):
        row = region()
        with self.assertRaisesRegex(ValueError, "not registered"):
            regional_ids([row], policy())
        with self.assertRaisesRegex(ValueError, "Stale"):
            regional_ids([], policy(regional_assets_by_id={"flag-gb-eng": "Flags/GB-ENG.png"}))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            regional_ids([row], policy(regional_assets_by_id={
                "flag-gb-eng": "Flags/GB-ENG.png", "flag-another": "Flags/GB-ENG.png"
            }))
        with self.assertRaisesRegex(ValueError, "Invalid permanent"):
            regional_ids([row], policy(regional_assets_by_id={"app-gb-eng": "Flags/GB-ENG.png"}))

    def test_regional_transition_allows_new_variants_but_not_renumbering(self):
        rows = [region()]
        new = [*rows, region("Regional/code-eng.png", "ENG")]
        before = policy(regional_assets_by_id={"flag-gb-eng": "Flags/GB-ENG.png"})
        after = policy(regional_assets_by_id={
            "flag-gb-eng": "Flags/GB-ENG.png", "flag-code-eng": "Regional/code-eng.png"
        })
        check_regional_transition(rows, before, new, after)
        after["regional_assets_by_id"]["flag-gb-eng"] = "Regional/code-eng.png"
        after["regional_assets_by_id"]["flag-code-eng"] = "Flags/GB-ENG.png"
        with self.assertRaisesRegex(ValueError, "must keep"):
            check_regional_transition(rows, before, new, after)
        with self.assertRaisesRegex(ValueError, "disappeared"):
            check_regional_transition(rows, before, rows, policy(
                regional_assets_by_id={"flag-england": "Flags/GB-ENG.png"}))

    def test_retired_regional_id_stays_reserved(self):
        active = policy(regional_assets_by_id={"flag-gb-eng": "Flags/GB-ENG.png"})
        retired = policy(regional_assets_by_id={"flag-gb-eng": None})
        check_regional_transition([region()], active, [], retired)
        with self.assertRaisesRegex(ValueError, "cannot be reused"):
            check_regional_transition([], retired, [region()], active)


if __name__ == "__main__":
    unittest.main()
