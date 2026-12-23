import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from scripts import refresh_sold_averages as sold

from scripts.refresh_sold_averages import (
    _normalize,
    alert_max_price,
    comparable_prices,
    model_excludes,
)


class SoldAverageTest(unittest.TestCase):
    def test_alert_price_is_15_percent_below_and_rounded_down(self):
        self.assertEqual(alert_max_price(580_850), 490_000)
        self.assertLessEqual(alert_max_price(580_850), 580_850 * 0.85)

    def test_comparable_prices_remove_floor_and_large_outlier(self):
        self.assertEqual(
            comparable_prices([50_000, 400_000, 500_000, 600_000, 2_000_000], 100_000),
            [400_000, 500_000, 600_000],
        )


class ExcludeKeywordTests(unittest.TestCase):
    def test_base_models_exclude_variants_and_accessories(self):
        s25 = model_excludes("Galaxy S25")
        self.assertIsNotNone(s25)
        for term in ("울트라", "플러스", "엣지", "fe", "케이스"):
            self.assertIn(term, s25)
        i16 = model_excludes("iPhone 16")
        for term in ("프로", "플러스", "맥스", "16e"):
            self.assertIn(term, i16)

    def test_iphone_pro_excludes_pro_max(self):
        self.assertEqual(model_excludes("iPhone 16 Pro")[:3], ["맥스", "max", "프로맥스"])

    def test_non_variant_models_keep_chart(self):
        self.assertIsNone(model_excludes("Sony a7 IV"))
        self.assertIsNone(model_excludes("Apple Watch Series 10"))

    def test_normalize_strips_space_and_lowercases(self):
        self.assertEqual(_normalize(" 갤럭시 S25 "), "갤럭시s25")


class RefreshTests(unittest.TestCase):
    def test_excludes(self):
        for model, term in [("Galaxy S23", "+"), ("Galaxy S25", "+"), ("iPhone 17", "air"),
                            ("iPhone 17", "에어"), ("iPhone 18 Pro", "max"), ("Galaxy Z Fold8", "ultra"),
                            ("Galaxy Tab S11", "울트라"), ("Galaxy Watch Ultra", "울트라2"),
                            ("ROG Ally X", "xbox"), ("RTX 4080", "super"), ("RX 9070", "xt"),
                            ("AirPods Max", "맥스2"), *((f"RTX {n}", "ti") for n in (4060, 3060, 3070, 5060))]:
            with self.subTest(model=model):
                self.assertIn(term, model_excludes(model))

    def page(self):
        stamp = datetime.now(sold.KST).strftime("%Y-%m-%d %H:%M:%S")
        return {"data": {"items": [dict(seq=i, state=state, sortDate=stamp, price=i * 100000, title=title)
                for i, (state, title) in enumerate([(0, "S25"), (1, "S25"), (3, "S25"), (3, "S25+")], 1)]}}

    @mock.patch.object(sold.time, "sleep")
    def test_sold_only_and_partial_failure(self, _):
        with mock.patch.object(sold, "request_json", side_effect=[self.page(), {"data": {"items": []}}]):
            self.assertEqual(sold.fetch_listing_prices("S25", 1, ["+"]), [300000])
        with mock.patch.object(sold, "request_json", side_effect=[self.page(), TimeoutError()]):
            with self.assertRaises(TimeoutError):
                sold.fetch_listing_prices("S25", 1, ["+"])

    def test_partial_merge_and_fallback(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(sold, "AGGREGATES", Path(tmp)), \
                mock.patch("sys.argv", ["refresh", "--model", "OM System TG-7"]), \
                mock.patch.object(sold, "query_words", return_value={"OM System TG-7": "올림푸스 TG-7"}), \
                mock.patch.object(sold, "fetch_prices", side_effect=[[], [650000]]) as fetch:
            path = Path(tmp) / f"sold-averages-{datetime.now(sold.KST).date()}.json"
            path.write_text(json.dumps({"rows": [{"model": "keep"}, {"model": "OM System TG-7"}]}))
            sold.main()
            rows = json.loads(path.read_text())["rows"]
            self.assertEqual(rows[0], {"model": "keep"})
            self.assertEqual(rows[1]["search_word"], "올림푸스 TG-7")
            self.assertEqual(rows[1]["average_price_krw"], 650000)
            self.assertEqual(fetch.call_count, 2)
            previous = path.read_bytes()
            fetch.side_effect = TimeoutError()
            with self.assertRaises(TimeoutError):
                sold.main()
            self.assertEqual(path.read_bytes(), previous)


if __name__ == "__main__":
    unittest.main()
