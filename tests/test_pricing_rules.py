import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from scripts import manage_db

from scripts.manage_db import build_site, compute_price_guide, connect, display_rows, ingest_payload, migrate

KST = timezone(timedelta(hours=9))


class PricingRulesTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.connection = connect(Path(self.temp.name) / "test.sqlite")
        migrate(self.connection)
        self.as_of = datetime(2026, 9, 20, 12, 0, tzinfo=KST)

    def tearDown(self):
        self.connection.close()
        self.temp.cleanup()

    def listing(self, listing_id, price, age_days, seller, *, model="Test Camera", state="active", sold_age_days=None):
        stamp = self.as_of - timedelta(days=age_days)
        return {
            "marketplace": "joongna", "external_listing_id": listing_id,
            "brand": "Test", "model": model, "variant": "Body",
            "seller_external_id": seller, "seller_name": seller,
            "title": f"{model} {listing_id}",
            "listing_url": f"https://web.joongna.com/product/{listing_id}",
            "price_krw": price, "state": state,
            "listed_at": stamp.isoformat(), "updated_at": stamp.isoformat(),
            "sold_at": ((self.as_of - timedelta(days=sold_age_days)).isoformat() if sold_age_days is not None else None),
            "is_comparable": True,
        }

    def safety(self, seller, count):
        return {
            "marketplace": "joongna", "seller_external_id": seller,
            "checked_at": self.as_of.isoformat(), "verification_status": "verified",
            "safe_trade_count": count,
            "source_url": f"https://web.joongna.com/user/{seller}",
        }

    def test_inactive_product_retains_history_but_is_not_exported(self):
        catalog = Path(self.temp.name) / "products.json"
        catalog.write_text(json.dumps({"products": [
            {"brand": "Test", "model": "Hidden", "variant": "Body", "active": False},
            {"brand": "Test", "model": "Visible", "variant": "Body"},
        ]}))
        with patch.object(manage_db, "CATALOG_PATH", catalog):
            manage_db.sync_catalog(self.connection)
            self.assertEqual(self.connection.execute("SELECT count(*) FROM products").fetchone()[0], 2)
            ingest_payload(self.connection, {
                "run_id": "history", "fetched_at": self.as_of.isoformat(),
                "listings": [self.listing("hidden", 100, 1, None, model="Hidden")],
            })
            self.assertEqual(self.connection.execute("PRAGMA foreign_key_check").fetchall(), [])
            compute_price_guide(self.connection, self.as_of.isoformat())
            output = Path(self.temp.name) / "dist"
            build_site(self.connection, output)
            rows = json.loads((output / "data.json").read_text())["rows"]
            self.assertEqual([row["model"] for row in rows], ["Visible"])
            self.assertNotIn('"model":"Hidden"', (output / "index.html").read_text())

    def test_only_latest_average_at_snapshot_is_used(self):
        directory = Path(self.temp.name)
        for day, price in [(18, 100), (20, 200), (21, 300)]:
            (directory / f"sold-averages-2026-09-{day}.json").write_text(json.dumps({"rows": [
                {"model": "Test Camera", "average_price_krw": price, "sample_size": day},
            ]}))
        ingest_payload(self.connection, {
            "run_id": "averages", "fetched_at": self.as_of.isoformat(),
            "listings": [self.listing("current", 200, 1, None)],
        })
        with patch.object(manage_db, "SOLD_AVERAGES_DIR", directory):
            run = compute_price_guide(self.connection, self.as_of.isoformat())
        row = display_rows(self.connection, run)[0]
        self.assertEqual((row["avg3"], row["n3"]), (200, 20))

    def test_auto_titles_and_floor_filter_current_and_historical_sold(self):
        self.as_of += timedelta(days=10)
        sold = [self.listing(key, price, 4, None, state="sold", sold_age_days=4)
                for key, price in [("bad", 210000), ("low", 1000), ("good", 300000)]]
        ingest_payload(self.connection, {
            "run_id": "past", "fetched_at": (self.as_of - timedelta(days=2)).isoformat(),
            "listings": sold + [self.listing("stale", 250000, 3, None)],
            "seller_safety_checks": [self.safety("seller", 1)],
        }, "data/imports/auto-2026-09-28.json", sold_only=True)
        self.assertEqual(self.connection.execute("SELECT count(*) FROM listing_observations").fetchone()[0], 3)
        ingest_payload(self.connection, {
            "run_id": "current", "fetched_at": self.as_of.isoformat(),
            "listings": [self.listing("bad-active", 200000, 1, None), self.listing("ok", 290000, 1, "seller")],
        }, "auto-2026-09-30.json")
        with patch.object(manage_db.normalize_mcp_refresh, "is_title_valid_for_catalog_item",
                          side_effect=lambda model, variant, title: "bad" not in title, create=True):
            run = compute_price_guide(self.connection, self.as_of.isoformat())
        row = display_rows(self.connection, run)[0]
        self.assertEqual((row["current"], row["safe"]), (290000, 290000))
        self.assertEqual((row["low6"], row["avg3"], row["n3"]), (300000, 300000, 1))

    def test_bootstrap_defaults_to_latest_with_full_history_opt_in(self):
        root = Path(self.temp.name)
        imports = root / "data" / "imports"
        imports.mkdir(parents=True)
        for day in (21, 22):
            stamp = self.as_of.replace(day=day).isoformat()
            (imports / f"auto-2026-09-{day}.json").write_text(json.dumps({
                "run_id": f"day-{day}", "fetched_at": stamp,
                "listings": [self.listing(str(day), 220000, 1, None)],
            }))
        with patch.object(manage_db, "ROOT", root), patch.object(manage_db, "import_legacy"):
            for all_snapshots, count in [(False, 1), (True, 2), (False, 1)]:
                manage_db.bootstrap(self.connection, all_snapshots)
                self.assertEqual(self.connection.execute("SELECT count(*) FROM pricing_runs").fetchone()[0], count)
                self.assertEqual(self.connection.execute("SELECT count(*) FROM listing_observations").fetchone()[0], count)
                self.assertEqual(manage_db.latest_run(self.connection)["id"], "day-22")

    def test_25_day_cutoff_and_safe_column(self):
        payload = {
            "run_id": "fixture", "fetched_at": self.as_of.isoformat(),
            "listings": [
                self.listing("old-cheap", 50, 26, "safe-seller"),
                self.listing("zero-low", 100, 2, "zero-seller"),
                self.listing("safe-low", 120, 2, "safe-seller"),
                self.listing("sold-10", 80, 10, "safe-seller", state="sold", sold_age_days=10),
                self.listing("sold-100", 70, 100, "safe-seller", state="sold", sold_age_days=100),
                self.listing("sold-190", 60, 190, "safe-seller", state="sold", sold_age_days=190),
            ],
            "seller_safety_checks": [self.safety("zero-seller", 0), self.safety("safe-seller", 2)],
        }
        ingest_payload(self.connection, payload)
        run_id = compute_price_guide(self.connection, self.as_of.isoformat(), "test-25-day")
        row = display_rows(self.connection, run_id)[0]
        self.assertEqual(row["current"], 100)
        self.assertEqual(row["currentUrl"], "https://web.joongna.com/product/zero-low")
        self.assertEqual(row["safe"], 120)
        self.assertEqual(row["safeUrl"], "https://web.joongna.com/product/safe-low")
        self.assertEqual(row["safety"], "주의 · 안전거래 0회")
        self.assertEqual(row["low6"], 70)
        self.assertEqual(row["avg3"], 80)
        self.assertEqual(row["n3"], 1)
        with tempfile.TemporaryDirectory() as output:
            build_site(self.connection, Path(output))
            html = (Path(output) / "index.html").read_text()
            self.assertIn("판매중은 최근 25일 이내만", html)
            self.assertIn('const ASOF="2026-09-20T12:00:00+09:00"', html)
            self.assertIn("55<b>FRIES</b>", html)
            self.assertIn('id="guide"', html)
            self.assertIn("확인 필요", html)
            self.assertIn("안전거래 이력 있는 판매자만", html)
            self.assertIn("이력 없는 매물도 보기", html)
            self.assertIn("function eff(x)", html)
            self.assertIn("판단 불가", html)
            self.assertIn("function judge(x)", html)
            self.assertIn("dealScore(a.x)-dealScore(b.x)", html)
            self.assertIn('aria-label="모델 검색"', html)
            self.assertNotIn("fonts.googleapis.com", html)
            self.assertNotIn("iconify", html)
            self.assertNotIn("<th>판매중-안전</th>", html)
            self.assertNotIn("priceCell('판매중-안전'", html)

    def test_unavailable_history_is_caution_but_safe_listing_remains(self):
        payload = {
            "run_id": "fixture-2", "fetched_at": self.as_of.isoformat(),
            "listings": [
                self.listing("unknown-low", 90, 1, None, model="Test Phone"),
                self.listing("verified-safe", 110, 1, "safe-seller", model="Test Phone"),
            ],
            "seller_safety_checks": [self.safety("safe-seller", 1)],
        }
        ingest_payload(self.connection, payload)
        run_id = compute_price_guide(self.connection, self.as_of.isoformat(), "test-unavailable")
        row = next(row for row in display_rows(self.connection, run_id) if row["model"] == "Test Phone")
        self.assertEqual(row["current"], 90)
        self.assertEqual(row["safety"], "주의 · 안전거래 이력 확인불가")
        self.assertEqual(row["safe"], 110)
        self.assertEqual(row["safeUrl"], "https://web.joongna.com/product/verified-safe")

    def test_reingesting_same_run_replaces_removed_observations(self):
        payload = {
            "run_id": "replace-fixture", "fetched_at": self.as_of.isoformat(),
            "listings": [self.listing("removed-on-refresh", 90, 1, None, model="Test Phone")],
            "seller_safety_checks": [],
        }
        ingest_payload(self.connection, payload)
        payload["listings"] = []
        ingest_payload(self.connection, payload)
        run_id = compute_price_guide(self.connection, self.as_of.isoformat(), "replace-fixture-price")
        row = display_rows(self.connection, run_id)[0]
        self.assertIsNone(row["current"])

    def test_earlier_day_observations_are_not_reused(self):
        earlier = self.as_of - timedelta(days=3)
        ingest_payload(
            self.connection,
            {
                "run_id": "fixture-earlier", "fetched_at": earlier.isoformat(),
                "listings": [self.listing("gone-since", 60, 3, "seller", model="Stale Phone")],
                "seller_safety_checks": [],
            },
        )
        ingest_payload(
            self.connection,
            {
                "run_id": "fixture-today", "fetched_at": self.as_of.isoformat(),
                "listings": [self.listing("still-here", 90, 1, "seller", model="Stale Phone")],
                "seller_safety_checks": [],
            },
        )
        run_id = compute_price_guide(self.connection, self.as_of.isoformat(), "test-same-day")
        row = next(row for row in display_rows(self.connection, run_id) if row["model"] == "Stale Phone")
        self.assertEqual(row["current"], 90)
        self.assertEqual(row["currentUrl"], "https://web.joongna.com/product/still-here")

    def test_sold_outliers_are_excluded_from_low6(self):
        sold = [
            self.listing(f"sold-{n}", price, 10 + n, "seller", model="Sold Camera", state="sold", sold_age_days=10 + n)
            for n, price in enumerate([150, 1000, 1100, 1200, 1500])
        ]
        ingest_payload(
            self.connection,
            {"run_id": "fixture-sold", "fetched_at": self.as_of.isoformat(), "listings": sold, "seller_safety_checks": []},
        )
        run_id = compute_price_guide(self.connection, self.as_of.isoformat(), "test-sold-outlier")
        row = next(row for row in display_rows(self.connection, run_id) if row["model"] == "Sold Camera")
        self.assertEqual(row["low6"], 1000)

    def test_sold_listings_from_earlier_days_accumulate(self):
        earlier = self.as_of - timedelta(days=5)
        ingest_payload(
            self.connection,
            {
                "run_id": "fixture-sold-earlier", "fetched_at": earlier.isoformat(),
                "listings": [self.listing("sold-earlier", 70, 30, None, model="Daily Sold", state="sold", sold_age_days=30)],
                "seller_safety_checks": [],
            },
        )
        ingest_payload(
            self.connection,
            {
                "run_id": "fixture-sold-today", "fetched_at": self.as_of.isoformat(),
                "listings": [self.listing("sold-today", 80, 1, None, model="Daily Sold", state="sold", sold_age_days=1)],
                "seller_safety_checks": [],
            },
        )
        run_id = compute_price_guide(self.connection, self.as_of.isoformat(), "test-sold-accumulate")
        row = next(row for row in display_rows(self.connection, run_id) if row["model"] == "Daily Sold")
        self.assertEqual(row["low6"], 70)
        self.assertEqual(row["low6Url"], "https://web.joongna.com/product/sold-earlier")

    def test_exactly_25_days_is_included(self):
        exact = self.listing("exact-25", 100, 25, "safe-seller", model="Boundary")
        too_old = self.listing("older-than-25", 50, 25, "safe-seller", model="Boundary")
        too_old["listed_at"] = (self.as_of - timedelta(days=25, seconds=1)).isoformat()
        too_old["updated_at"] = too_old["listed_at"]
        ingest_payload(
            self.connection,
            {
                "run_id": "fixture-boundary",
                "fetched_at": self.as_of.isoformat(),
                "listings": [exact, too_old],
                "seller_safety_checks": [self.safety("safe-seller", 1)],
            },
        )
        run_id = compute_price_guide(
            self.connection, self.as_of.isoformat(), "test-boundary"
        )
        row = next(row for row in display_rows(self.connection, run_id) if row["model"] == "Boundary")
        self.assertEqual(row["current"], 100)
        self.assertEqual(row["safe"], 100)

    def test_same_day_verified_history_and_note_survive_refresh(self):
        ingest_payload(
            self.connection,
            {
                "run_id": "fixture-preserve",
                "fetched_at": self.as_of.isoformat(),
                "listings": [self.listing("active", 100, 1, None, model="Preserved")],
            },
        )
        product = self.connection.execute(
            "SELECT id FROM products WHERE model = 'Preserved'"
        ).fetchone()["id"]
        self.connection.execute(
            """
            INSERT INTO pricing_runs(
              id, as_of, ruleset_id, current_listing_max_age_days, source_kind,
              source_ref, rules_json, created_at
            ) VALUES ('legacy-preserve', ?, 'legacy', 60, 'legacy_snapshot', NULL, '{}', ?)
            """,
            (self.as_of.isoformat(), self.as_of.isoformat()),
        )
        self.connection.execute(
            """
            INSERT INTO price_guide_rows(
              pricing_run_id, product_id, low6_price_krw, low6_url,
              avg3_price_krw, avg3_sample_size, safety_label, note, sort_order
            ) VALUES ('legacy-preserve', ?, 70, 'https://web.joongna.com/product/history',
                      80, 3, '주의', '기존 검수 메모', 0)
            """,
            (product,),
        )
        self.connection.commit()
        run_id = compute_price_guide(self.connection, self.as_of.isoformat(), "test-preserve")
        row = next(row for row in display_rows(self.connection, run_id) if row["model"] == "Preserved")
        self.assertEqual(row["low6"], 70)
        self.assertEqual(row["low6Url"], "https://web.joongna.com/product/history")
        self.assertEqual(row["avg3"], 80)
        self.assertEqual(row["n3"], 3)
        self.assertEqual(row["note"], "기존 검수 메모")


if __name__ == "__main__":
    unittest.main()
