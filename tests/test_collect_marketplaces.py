import io
import json
import threading
import unittest
import urllib.error
from datetime import datetime, timezone
from unittest import mock

from scripts import collect_marketplaces as collector


def joongna_page(*items):
    return {"data": {"totalSize": len(items), "items": list(items)}}


def joongna_raw(seq, state, sort_date, price=500_000):
    return {"seq": seq, "title": f"리코 gr3 {seq}", "price": price, "state": state, "sortDate": sort_date, "storeSeq": 77}


class JoongnaCollectorTest(unittest.TestCase):
    def test_splits_on_sale_and_sold_and_stops_at_cutoff(self):
        pages = [
            joongna_page(
                joongna_raw(1, 0, "2026-10-09 10:00:00"),
                joongna_raw(2, 3, "2026-10-08 10:00:00"),
                joongna_raw(3, 1, "2026-10-08 09:00:00"),
                joongna_raw(4, 0, "2026-08-01 09:00:00"),
            ),
            joongna_page(joongna_raw(5, 0, "2026-10-01 10:00:00")),
        ]
        cutoff = datetime(2026, 9, 14, tzinfo=timezone.utc)
        with mock.patch.object(collector, "request_json", side_effect=pages) as request, \
                mock.patch.object(collector.time, "sleep"):
            result = collector.collect_joongna("리코 gr3", cutoff, max_pages=5)
        self.assertEqual(request.call_count, 1)
        self.assertEqual([item["sequence"] for item in result["available_listings"]], [1])
        sold = result["sold_price_history"]["listings"]
        self.assertEqual([item["sequence"] for item in sold], [2])
        self.assertEqual(sold[0]["sorted_at"], "2026-10-08T10:00:00+09:00")
        self.assertEqual(sold[0]["seller_id"], 77)
        self.assertEqual(sold[0]["listing_url"], "https://web.joongna.com/product/2")


class BunjangCollectorTest(unittest.TestCase):
    def test_skips_ads_and_follows_cursor(self):
        def page(items, cursor):
            return {"data": {"responses": {"mainGrid": {"searchResponse": {
                "data": items, "cursor": cursor, "totalCount": 3,
            }}}}}

        product = {"type": "PRODUCT", "ad": False, "status": "SELLING", "price": 400_000, "shop": {"uid": 9}}
        pages = [
            page([
                {**product, "pid": 10, "name": "리코 gr3", "updatedAt": "2026-10-09T01:00:00Z"},
                {"type": "EXT_AD", "pid": None},
                {**product, "pid": 11, "name": "광고", "ad": True, "updatedAt": "2026-10-09T01:00:00Z"},
            ], "next"),
            page([{**product, "pid": 12, "name": "리코 gr3", "updatedAt": "2026-10-08T01:00:00Z"}], None),
        ]
        cutoff = datetime(2026, 9, 14, tzinfo=timezone.utc)
        with mock.patch.object(collector, "request_json", side_effect=pages) as request, \
                mock.patch.object(collector.time, "sleep"):
            result = collector.collect_bunjang("리코 gr3", cutoff, max_pages=5)
        self.assertIn("cursor=next", request.call_args_list[1].args[0])
        self.assertEqual([item["product_id"] for item in result["listings"]], [10, 12])
        self.assertEqual(result["listings"][0]["seller_id"], 9)
        self.assertEqual(result["listings"][0]["listing_url"], "https://m.bunjang.co.kr/products/10")


class SearchQueryConfigTest(unittest.TestCase):
    def test_every_active_catalog_model_has_one_search_word(self):
        import json

        queries = json.loads(collector.QUERIES.read_text())["queries"]
        catalog = json.loads((collector.ROOT / "data" / "catalog" / "products.json").read_text())["products"]
        models = [query["model"] for query in queries]
        self.assertEqual(len(models), len(set(models)))
        self.assertEqual(set(models), {product["model"] for product in catalog if product.get("active", True)})
        self.assertTrue(all(query["search_word"].strip() for query in queries))


class JoongnaDescriptionTest(unittest.TestCase):
    def test_reads_referenced_text_chunk(self):
        from scripts.collect_marketplaces import joongna_description_from_html
        body = "용량 256GB\n잔상 없음 😀"
        size = format(len(body.encode()), "x")
        chunks = [
            [1, f'6:["$","x",null,{{"productTitle":"아이폰","productDescription":"$41"}}]\n'],
            [1, f"41:T{size},{body}"],
        ]
        html = "".join(f"<script>self.__next_f.push({json.dumps(chunk, ensure_ascii=False)})</script>" for chunk in chunks)
        self.assertEqual(joongna_description_from_html(html), body)

    def test_inline_description(self):
        from scripts.collect_marketplaces import joongna_description_from_html
        chunk = [1, '6:{"productDescription":"바로 적힌 본문"}']
        html = f"<script>self.__next_f.push({json.dumps(chunk, ensure_ascii=False)})</script>"
        self.assertEqual(joongna_description_from_html(html), "바로 적힌 본문")

    def test_missing_vs_empty(self):
        self.assertIsNone(collector.joongna_description_from_html("blocked"))
        html = f'<script>self.__next_f.push({json.dumps([1, json.dumps(dict(productDescription=""), separators=(",", ":"))])})</script>'
        self.assertEqual(collector.joongna_description_from_html(html), "")
        with mock.patch.object(collector, "request_json", side_effect=[{}, {"data": {"product": {"description": ""}}}]):
            self.assertIsNone(collector.bunjang_description("1"))
            self.assertEqual(collector.bunjang_description("2"), "")


class TransportTest(unittest.TestCase):
    @mock.patch.object(collector.time, "sleep")
    def test_retry_and_close(self, _):
        for code, calls in [(400, 1), (404, 1), (403, 3), (429, 3), (500, 3)]:
            errors = [urllib.error.HTTPError("https://example.org", code, "", {}, io.BytesIO()) for _ in range(calls)]
            with mock.patch.object(collector.urllib.request, "urlopen", side_effect=errors) as get:
                with self.assertRaises(urllib.error.HTTPError):
                    collector.request_json("https://example.org")
                self.assertEqual(get.call_count, calls)
                self.assertTrue(all(e.closed for e in errors))

    def test_parallel_search_and_redaction(self):
        barrier = threading.Barrier(2, timeout=2)
        def search(*args):
            barrier.wait()
            return {"listings": []}
        def fail(*args):
            barrier.wait()
            raise ValueError("seller_id 1234567")
        with mock.patch.object(collector, "collect_joongna", fail), mock.patch.object(collector, "collect_bunjang", search), \
                mock.patch.object(collector, "REQUEST_DELAY_SECONDS", 0), mock.patch.object(collector, "timestamp", return_value="end"):
            raw, failures = collector.collect("test", [{"model": "a", "search_word": "a"}], 25, 1, 1)
        self.assertEqual(raw["fetched_at"], "end")
        self.assertIn("started_at", raw["notes"])
        self.assertEqual(failures, ["a / joongna: ValueError"])
        self.assertNotIn("1234567", str(raw))

    def test_one_market_failure_stops_run(self):
        with mock.patch("sys.argv", ["collect", "out", "--run-id", "test"]), \
                mock.patch.object(collector, "collect", side_effect=lambda run, qs, *_: ({}, ["error"] * len(qs))), \
                mock.patch.object(collector.Path, "write_text"), mock.patch.object(collector.Path, "mkdir"), \
                mock.patch("sys.stderr", new_callable=io.StringIO):
            with self.assertRaises(SystemExit):
                collector.main()


if __name__ == "__main__":
    unittest.main()
