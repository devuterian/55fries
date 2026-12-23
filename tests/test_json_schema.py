import unittest

from scripts.validate_json import ROOT, validate, validator


class JsonSchemaTest(unittest.TestCase):
    def test_listing_import_contract_and_external_safety_ref(self):
        payload = validate(
            ROOT / "tests" / "fixtures" / "listing-import.valid.json",
            "listing-import.schema.json",
        )
        self.assertEqual(payload["seller_safety_checks"][0]["safe_trade_count"], 0)

    def test_verified_trade_count_must_be_nonnegative_integer(self):
        schema = validator("listing-import.schema.json")
        payload = validate(ROOT / "tests" / "fixtures" / "listing-import.valid.json", "listing-import.schema.json")
        check = payload["seller_safety_checks"][0]
        for value in (None, -1, True):
            with self.subTest(value=value):
                check["safe_trade_count"] = value
                self.assertFalse(schema.is_valid(payload))
        check.update(verification_status="unavailable", safe_trade_count=None)
        self.assertTrue(schema.is_valid(payload))


if __name__ == "__main__":
    unittest.main()
