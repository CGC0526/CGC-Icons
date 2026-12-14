import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from check_artwork_changes import align_regional_names, changes, slug, validate


class ArtworkChanges(unittest.TestCase):
    def setUp(self):
        self.policy={"reviews":{},"removals":{}}

    def test_unchanged_catalog_does_not_need_new_evidence(self):
        self.assertEqual(validate(*changes({"app:A":{"fingerprint":"abc"}},{"app:A":{"fingerprint":"abc"}},{},{}),self.policy),[])

    def test_new_or_changed_asset_needs_version_bound_evidence(self):
        change={"app:A":"new"}
        self.assertTrue(validate(change,{},self.policy))
        self.policy["reviews"]["app:A"]={"fingerprint":"previous","status":"upstream-terms","source":"https://example.org/source","evidence":"https://example.org/license","reviewed_on":"2026-12-14","note":"Retain original MIT attribution."}
        self.assertTrue(validate(change,{},self.policy))
        self.policy["reviews"]["app:A"]["fingerprint"]="new"
        self.assertFalse(validate(change,{},self.policy))
        self.policy["reviews"]["app:A"]["status"]="pending"
        self.assertTrue(validate(change,{},self.policy))

    def test_provisional_requires_batch_approval(self):
        change={"app:A":"new"}
        d={"fingerprint":"new","status":"provisional","source":"https://example.org/asset",
           "evidence":"https://example.org/project","reviewed_on":"2026-12-14","note":"Per-asset rights remain unchecked."}
        self.policy["reviews"]["app:A"]=d
        self.assertTrue(validate(change,{},self.policy))
        d.update(approved_by="CGC0526",approved_on="2026-12-14")
        self.assertFalse(validate(change,{},self.policy))
        self.assertTrue(validate({"app:A":"changed-again"}, {}, self.policy))

    def test_source_only_needs_no_permission_link(self):
        entry={"fingerprint":"new","status":"source-only","source":"https://example.org/asset",
               "reviewed_on":"2026-12-14","note":"Publisher source; use rights are unverified."}
        self.policy["reviews"]["app:A"]=entry
        self.assertFalse(validate({"app:A":"new"},{},self.policy))
        self.assertTrue(validate({"app:A":"newer"},{},self.policy))
        for invalid in ("https://apps.apple.com/us/app/logo/id123", "https://cdn.mzstatic.com/icon.png", "https://itunes.apple.com/lookup"):
            entry["source"]=invalid
            self.assertTrue(validate({"app:A":"new"},{},self.policy))
        entry.pop("source")
        self.assertTrue(validate({"app:A":"new"},{},self.policy))

    def test_authorization_reference_without_public_asset_source(self):
        self.policy["reviews"]["app:A"]={
            "fingerprint":"new","status":"user-authorized","evidence":"https://example.org/auth",
            "reviewed_on":"2026-12-14","note":"Owner supplied and authorized this edition."}
        self.assertFalse(validate({"app:A":"new"},{},self.policy))
        self.policy["reviews"]["app:A"].pop("evidence")
        self.assertTrue(validate({"app:A":"new"},{},self.policy))

    def test_apple_artwork_requires_version_and_affirmed_public_scope(self):
        row={"fingerprint":"f", "status":"user-authorized", "source":"https://apps.apple.com/us/app/id123",
             "evidence":"https://example.org/scope", "reviewed_on":"2026-12-14", "note":"Recorded publication scope."}
        self.policy["reviews"]["app:A"]=row
        self.assertTrue(validate({"app:A":"f"}, {}, self.policy))
        row["scope"]="public-redistribution"
        self.assertFalse(validate({"app:A":"f"}, {}, self.policy))
        self.assertTrue(validate({"app:A":"other"}, {}, self.policy))
        row["evidence"]="https://testflight.apple.com/join/example"
        self.assertTrue(validate({"app:A":"f"}, {}, self.policy))

    def test_owner_only_for_removal_or_delisting(self):
        old={"app:A":{"fingerprint":"old"},"vpn:A":{"fingerprint":"vpn"}}
        new={"app:A":{"fingerprint":"old"}}
        diff=changes(old,new,{"IconSet/Flags/old.png":"blob"},{})
        self.assertEqual(diff[1],{"vpn:A":"vpn","file:IconSet/Flags/old.png":slug("blob")})
        self.assertEqual(len(validate(*diff,self.policy)),2)
        for key,fp in diff[1].items():
            self.policy["removals"][key]={"fingerprint":fp,"approved_by":"CGC0526","approved_on":"2026-12-14","reason":"Owner asked explicitly to remove this entry."}
        self.assertFalse(validate(*diff,self.policy))

    def test_link_change_is_detected(self):
        old={"stable:flag":{"fingerprint":"a","link":"old"}}
        new={"stable:flag":{"fingerprint":"b","link":"new"}}
        self.assertEqual(changes(old,new,{},{}),({"stable:flag":"b"},{"stable:flag":"a"}))

    def test_regional_rename_keeps_release_identity_and_still_checks_new_artwork(self):
        old={"flag:Old":{"fingerprint":"old","path":"a.png"}}
        new={"flag:Corrected":{"fingerprint":"new","path":"b.png"}}
        same=align_regional_names(old,new,{"flag:Old":"flag:Corrected"})
        self.assertEqual(changes(same,new,{},{}),({"flag:Corrected":"new"},{}))
        self.assertEqual(changes(old,{}, {}, {})[1],{"flag:Old":"old"})
        with self.assertRaisesRegex(ValueError,"Ambiguous"):
            align_regional_names(old,{**old,**new},{"flag:Old":"flag:Corrected"})

    def test_unsafe_evidence_rejected(self):
        for url in ("http://example.org/test","https://x.internal/doc","https://x.test/doc?token=secret","https://user:pass@x.test/doc"):
            self.policy["reviews"]["app:A"]={"fingerprint":"f","status":"project-owned","evidence":url,"reviewed_on":"2026-12-14","note":"Retain copyright notice."}
            self.assertTrue(validate({"app:A":"f"},{},self.policy))

    def test_metadata_only_or_archive_reclassification_no_asset_change(self):
        old={"app:A":{"fingerprint":"old","path":"IconSet/a.png"}}
        new={"archive:IconSet/a.png":{"fingerprint":"archive","path":"IconSet/a.png"}}
        self.assertEqual(changes(old,new,{"IconSet/a.png":"sha"},{"IconSet/a.png":"sha"}),({},{"app:A":"old"}))


def load_tests(loader, suite, pattern):
    # Keep focused identity, preflight and rollback tests in the existing PR
    # workflow. Ordinary discovery already collects their test files separately.
    if pattern == "test_artwork_changes.py":
        suite.addTests(loader.loadTestsFromNames([
            "test_catalog_identity", "test_release_links", "test_restore_app_icon"
        ]))
    return suite


if __name__=="__main__":
    unittest.main()
