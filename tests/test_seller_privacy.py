import os
import unittest
from unittest import mock

from scripts import seller_privacy
from scripts.seller_privacy import SaltMissing, load_salt, pseudonym, scrub_payload


def sample():
    return {
        "listings": [
            {"marketplace": "bunjang", "seller_external_id": "123456789", "seller_name": "가짜이름",
             "raw": {"source_item": {"seller_id": 123456789, "seller_name": "가짜이름", "title": "x"}}},
            {"marketplace": "joongna", "seller_external_id": "987654321", "seller_name": None,
             "raw": {"source_item": {"seller_id": "987654321"}}},
            {"marketplace": "joongna", "seller_external_id": None, "seller_name": None, "raw": {}},
        ],
        "seller_safety_checks": [
            {"marketplace": "joongna", "seller_external_id": "987654321", "source_url": "https://web.joongna.com/store/987654321",
             "raw": {"seller_error": "987654321 실패"}},
        ],
    }


class SellerPrivacyTest(unittest.TestCase):
    def test_original_ids_disappear(self):
        import json
        out = scrub_payload(sample(), b"salt")
        text = json.dumps(out, ensure_ascii=False)
        for original in ("123456789", "987654321", "가짜이름"):
            self.assertNotIn(original, text)
        self.assertIsNone(out["listings"][2]["seller_external_id"])

    def test_same_seller_same_hash_and_matches_across_tables(self):
        out = scrub_payload(sample(), b"salt")
        self.assertEqual(out["listings"][1]["seller_external_id"], out["seller_safety_checks"][0]["seller_external_id"])
        self.assertEqual(out["listings"][1]["seller_external_id"], pseudonym(b"salt", "joongna", "987654321"))
        self.assertEqual(len(out["listings"][0]["seller_external_id"]), 16)

    def test_different_salt_changes_hash(self):
        self.assertNotEqual(pseudonym(b"a", "joongna", "1"), pseudonym(b"b", "joongna", "1"))

    def test_missing_salt_stops(self):
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(seller_privacy.Path, "is_file", return_value=False):
            with self.assertRaises(SaltMissing):
                load_salt()

    def test_salt_precedence(self):
        with mock.patch.dict(os.environ, {"FIVEFIVEFRIES_SALT": "new", "SALMANHANGA_SALT": "old"}, clear=True), \
                mock.patch.object(seller_privacy.Path, "is_file", side_effect=[True, False, False, True]), \
                mock.patch.object(seller_privacy.Path, "read_text", side_effect=["new-file", "old-file"]):
            self.assertEqual(load_salt(), b"new")
            del os.environ["FIVEFIVEFRIES_SALT"]
            self.assertEqual(load_salt(), b"new-file")
            self.assertEqual(load_salt(), b"old")
            del os.environ["SALMANHANGA_SALT"]
            self.assertEqual(load_salt(), b"old-file")


if __name__ == "__main__":
    unittest.main()
