import io
import subprocess
import unittest
from unittest import mock

from scripts import manage_joongna_alerts as alerts

from scripts.manage_joongna_alerts import DEFAULT_MIN_PRICE, alerts_by_keyword, keyword_payload


class JoongnaAlertTest(unittest.TestCase):
    def test_keyword_payload_keeps_price_range_and_safe_defaults(self):
        payload = keyword_payload("  갤럭시 S23 울트라  ", min_price=300000, max_price=650000, average=800000)

        self.assertEqual(payload["tagKeywordName"], "갤럭시 S23 울트라")
        self.assertEqual(payload["productStartPrice"], 300000)
        self.assertEqual(payload["productEndPrice"], 650000)
        self.assertEqual(payload["productCondition"], 3)
        self.assertEqual(payload["productColor"], "ZZZZZZ")
        self.assertEqual(payload["keywordLocation"], [])
        self.assertTrue(payload["isKeywordDuplicateCheck"])

    def test_update_payload_includes_keyword_sequence(self):
        payload = keyword_payload(
            "갤럭시 S23 울트라", min_price=None, max_price=600000, user_keyword_seq=1234, average=800000
        )

        self.assertEqual(payload["userKeywordSeq"], 1234)
        self.assertEqual(payload["productStartPrice"], DEFAULT_MIN_PRICE)

    def test_rejects_price_below_default_floor(self):
        with self.assertRaisesRegex(ValueError, "100,000원 이상"):
            keyword_payload("S23 Ultra", min_price=0, max_price=600000)

    def test_rejects_max_price_below_min_price(self):
        with self.assertRaisesRegex(ValueError, "최저 가격보다 낮을 수 없습니다"):
            keyword_payload("S23 Ultra", min_price=200000, max_price=100000)

    def test_alert_lookup_ignores_api_keyword_case_normalization(self):
        alerts = alerts_by_keyword([{"tagKeywordName": "갤럭시 S24 울트라"}])
        self.assertIn("갤럭시 s24 울트라", alerts)

    def test_session_never_in_argv_or_error(self):
        session = {"accessToken": "fake-secret"}
        with mock.patch.object(alerts, "read_session", return_value=session), mock.patch.object(subprocess, "run") as run:
            alerts.save_session(session)
            self.assertEqual(run.call_args.args[0], ["security", "-i"])
            self.assertIn("fake-secret".encode().hex(), run.call_args.kwargs["input"])
        with mock.patch("sys.argv", ["alerts", "list"]), mock.patch("sys.stderr", new_callable=io.StringIO) as log, \
                mock.patch.object(alerts, "api", side_effect=subprocess.CalledProcessError(7, ["fake-secret"])):
            with self.assertRaises(SystemExit):
                alerts.main()
            self.assertNotIn("fake-secret", log.getvalue())
            self.assertIn("7", log.getvalue())

    def test_price_policy(self):
        for word, maximum, average in [("iPhone", 400000, 500000), ("아이폰", 430000, 500000),
                                       ("아이폰", 420001, 500000), ("아이폰", 400000, None)]:
            with self.assertRaises(ValueError):
                keyword_payload(word, min_price=None, max_price=maximum, average=average)
        self.assertEqual(keyword_payload("아이폰", min_price=None, max_price=None, average=500000)["productEndPrice"], 420000)

    def test_add_uses_average_and_checks_server_count(self):
        row = dict(search_word="아이폰 17", alert_keywords=["아이폰17"], sample_size=10, average_price_krw=500000)
        args = alerts.build_parser().parse_args(["add", "아이폰17"])
        with mock.patch.object(alerts, "average_rows", return_value=[row]), \
                mock.patch.object(alerts, "api", side_effect=[{"data": {"keywordVOS": []}}, {}, {"data": {"keywordVOS": []}}]) as api:
            with self.assertRaisesRegex(RuntimeError, "개수"):
                args.handler(args)
            self.assertEqual(api.call_args_list[1].args[2]["productEndPrice"], 420000)
            row["sample_size"] = 0
            with self.assertRaises(ValueError):
                args.handler(args)
            self.assertEqual(api.call_count, 3)

    def test_preserve_and_verify(self):
        old = dict(userKeywordSeq=1, tagKeywordName="아이폰", productStartPrice=200000, productEndPrice=300000, keywordLocation=[7])
        args = alerts.build_parser().parse_args(["update", "1", "아이폰", "--max-price", "400000"])
        with mock.patch.object(alerts, "average_for", return_value=500000), \
                mock.patch.object(alerts, "api", side_effect=[{"data": {"keywordVOS": [old]}}, {}, {"data": {"keywordVOS": [old]}}]) as api:
            with self.assertRaisesRegex(RuntimeError, "가격 범위"):
                args.handler(args)
            payload = api.call_args_list[1].args[2]
            self.assertEqual(payload["productStartPrice"], 200000)
            self.assertEqual(payload["keywordLocation"], [7])
            self.assertEqual(api.call_args_list[-1].args[0], "GET")

    def test_sync_missing_samples_and_invalid_max(self):
        row = dict(alert_keywords=["아이폰"], sample_size=0, average_price_krw=None, alert_max_price_krw=500000)
        args = alerts.build_parser().parse_args(["sync-discounts", "--add-missing"])
        with mock.patch.object(alerts, "average_rows", return_value=[row]), mock.patch.object(alerts, "current_alerts", return_value=[]), \
                mock.patch.object(alerts, "api") as api:
            args.handler(args)
            row.update(sample_size=1, average_price_krw=500000)
            with self.assertRaises(ValueError):
                args.handler(args)
            api.assert_not_called()


if __name__ == "__main__":
    unittest.main()
