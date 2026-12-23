import io
import json
import tempfile
import threading
from pathlib import Path
import unittest
import urllib.error
from unittest import mock

from scripts import daily_refresh


def forbidden():
    return urllib.error.HTTPError("https://web.joongna.com/product/1", 403, "Forbidden", {}, None)


class DetailFetcherTest(unittest.TestCase):
    def setUp(self):
        patches = [
            mock.patch.object(daily_refresh, "BLOCKED_COOLDOWN_SECONDS", 0),
            mock.patch.object(daily_refresh, "REQUEST_DELAY_SECONDS", 0),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def test_retries_after_block(self):
        calls = iter([forbidden(), "본문"])

        def fake(_):
            value = next(calls)
            if isinstance(value, Exception):
                raise value
            return value

        with mock.patch.object(daily_refresh, "joongna_description", fake):
            fetcher = daily_refresh.DetailFetcher()
            self.assertEqual(fetcher.fetch_all([("joongna", "1")]), {("joongna", "1"): "본문"})
            self.assertEqual(fetcher.blocked["joongna"], 1)

    def test_gives_up_marketplace_and_leaves_unread_out(self):
        def always_blocked(_):
            raise forbidden()

        with mock.patch.object(daily_refresh, "joongna_description", always_blocked), \
                mock.patch.object(daily_refresh, "bunjang_description", lambda _: "번장 본문"):
            fetcher = daily_refresh.DetailFetcher()
            keys = [("joongna", str(index)) for index in range(daily_refresh.BLOCKED_GIVE_UP + 10)] + [("bunjang", "9")]
            results = fetcher.fetch_all(keys)
        self.assertEqual(results, {("bunjang", "9"): "번장 본문"})
        self.assertEqual(fetcher.blocked["joongna"], daily_refresh.BLOCKED_GIVE_UP)

    def test_parallel_market_details(self):
        barrier = threading.Barrier(2, timeout=2)
        def fetch(key):
            barrier.wait()
            return key
        with mock.patch.object(daily_refresh, "joongna_description", fetch), mock.patch.object(daily_refresh, "bunjang_description", fetch):
            keys = [("joongna", "1"), ("bunjang", "2")]
            self.assertEqual(daily_refresh.DetailFetcher().fetch_all(keys), {key: key[1] for key in keys})

    def test_consecutive_not_cumulative(self):
        fetcher = daily_refresh.DetailFetcher()
        with mock.patch.object(daily_refresh, "joongna_description", side_effect=[forbidden(), ""] * 8):
            for i in range(8):
                self.assertEqual(fetcher.fetch("joongna", str(i)), "")
        self.assertEqual(fetcher.streak["joongna"], 0)


class SafetyTests(unittest.TestCase):
    def listing(self, i):
        return dict(marketplace="joongna", external_listing_id=str(i), seller_external_id=str(i),
                    price_krw=i, variant="128GB", model="phone", brand="brand", state="active",
                    updated_at="2026-10-08T11:00:00+09:00", raw={})

    def test_cache_uses_salt_and_preserves_date(self):
        payload = dict(fetched_at="2026-10-09T11:00:00+09:00", listings=[self.listing(1234567)])
        check = dict(marketplace="joongna", verification_status="verified", safe_trade_count=2,
                     checked_at="2026-10-08T11:00:00+09:00", seller_external_id=daily_refresh.pseudonym(b"a", "joongna", "1234567"))
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(daily_refresh, "IMPORTS_DIR", Path(tmp)):
            (Path(tmp) / "auto-2026-10-08.json").write_text(json.dumps({"seller_safety_checks": [check]}))
            cache = daily_refresh.recent_checks(payload["fetched_at"])
        with mock.patch.object(daily_refresh, "joongna_safe_trade_count", side_effect=ValueError("1234567")) as get, \
                mock.patch("sys.stderr", new_callable=io.StringIO) as errors:
            daily_refresh.attach_joongna_safety(payload, salt=b"a", cache=cache)
            get.assert_not_called()
            self.assertEqual(payload["seller_safety_checks"][0]["raw"]["cached_checked_at"], check["checked_at"])
            daily_refresh.attach_joongna_safety(payload, salt=b"b", cache=cache)
            get.assert_called_once()
            self.assertNotIn("1234567", errors.getvalue())

    def test_safe_winner_defect_promotes_next(self):
        def normalize(raw, catalog, descriptions):
            listings = [self.listing(i) for i in range(1, 10)]
            if ("joongna", "7") in descriptions:
                listings[6]["variant"] = daily_refresh.DEFECT_VARIANT
            return dict(fetched_at="2026-10-09T11:00:00+09:00", listings=listings)
        batches = []
        def read(keys):
            batches.append(keys)
            return dict.fromkeys(keys, "본문")
        with mock.patch.object(daily_refresh, "normalize", normalize), mock.patch.object(daily_refresh, "recent_checks", return_value={}), \
                mock.patch.object(daily_refresh.DetailFetcher, "fetch_all", side_effect=read), \
                mock.patch.object(daily_refresh, "joongna_safe_trade_count", side_effect=lambda seller: int(seller) >= 7), \
                mock.patch("sys.stdout", new_callable=io.StringIO) as logs:
            result = daily_refresh.normalize_with_descriptions({}, {}, salt=b"salt")
        self.assertEqual(batches[1:], [[("joongna", "7")], [("joongna", "8")]])
        self.assertIn(("joongna", "8"), daily_refresh.visible_keys(result))
        self.assertIn("이동 1건", logs.getvalue())


if __name__ == "__main__":
    unittest.main()
