import json
import unittest
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

from scripts import normalize_mcp_refresh as refresh

from scripts.normalize_mcp_refresh import (
    DEFECT_VARIANT, UNKNOWN_CAPACITY_VARIANT, body_capacity, capacity, choose_variant, classify, comparable,
    is_title_valid_for_catalog_item as valid, mentions_defect, model_matches, normalize, normalize_v2,
)


class ModelMatchTest(unittest.TestCase):
    def test_rejects_nearby_models(self):
        cases = [
            ("iPhone 16", "아이폰 16pro 256GB"),
            ("iPhone 17", "아이폰 17e 256GB"),
            ("Canon R1", "캐논 R10 바디"),
            ("Nikon Zf", "니콘 Zfc 바디"),
            ("Sony FX3", "소니 FX30 바디"),
            ("Fujifilm X-E5", "후지 X-E4 바디, X-E5 문의"),
            ("Fujifilm X100VI", "후지 X100V, X100VI 문의"),
            ("Sony a7C II", "소니 a7c 실버 블랙 바디 민트급 a7c2 a7cii"),
        ]
        for model, title in cases:
            with self.subTest(model=model, title=title):
                self.assertFalse(model_matches(model, title))

    def test_accepts_exact_models(self):
        self.assertTrue(model_matches("iPhone 16 Pro", "아이폰16 프로 256GB"))
        self.assertTrue(model_matches("Canon R10", "캐논 R10 바디"))
        self.assertTrue(model_matches("Sony a7 III", "소니 A7M3 바디"))
        self.assertTrue(model_matches("Sony a7C II", "소니 A7C II 바디"))

    def test_separates_new_nearby_models(self):
        cases = [
            ("iPhone 14 Pro", "아이폰 14 프로맥스 256GB"),
            ("Ricoh GR IV", "리코 GR III HDF 카메라"),
            ("Ricoh GR IV", "리코 GR IV HDF 카메라"),
            ("GoPro MISSION 1", "고프로 Mission 1 Pro"),
            ("MacBook Pro M4 Pro", "맥북프로 16 M4 Max"),
        ]
        for model, title in cases:
            with self.subTest(model=model, title=title):
                self.assertFalse(model_matches(model, title))

    def test_separates_added_phone_models(self):
        rejected = [
            ("iPhone 16", "아이폰 16e 128GB"),
            ("iPhone 15", "아이폰 15 프로 256GB"),
            ("iPhone 15", "아이폰15 플러스 128"),
            ("iPhone 13", "아이폰 13 미니 128GB"),
            ("iPhone 13 Pro", "아이폰 13 프로맥스 256GB"),
            ("Galaxy Z Flip7", "갤럭시 Z 플립7 FE 256GB"),
            ("Galaxy S24", "갤럭시 S24 울트라 256GB"),
            ("Galaxy S24", "갤럭시 S24 FE 256GB"),
            ("Galaxy S23", "갤럭시 S23+ 256GB"),
        ]
        for model, title in rejected:
            with self.subTest(model=model, title=title):
                self.assertFalse(model_matches(model, title))
        accepted = [
            ("iPhone 16e", "아이폰 16e 128GB"),
            ("iPhone 17 Pro Max", "아이폰17 프로맥스 512GB"),
            ("Galaxy Z Flip7 FE", "갤럭시 Z 플립7 FE 256GB"),
            ("Galaxy S24+", "갤럭시 S24 플러스 256GB"),
            ("Galaxy S23 FE", "갤럭시 S23 FE 256GB"),
        ]
        for model, title in accepted:
            with self.subTest(model=model, title=title):
                self.assertTrue(model_matches(model, title))

    def test_two_terabyte_capacity(self):
        self.assertEqual(choose_variant("iPhone 17 Pro Max", ["256GB", "512GB", "1TB", "2TB"], "아이폰 17 프로맥스 2TB"), "2TB")

    def test_assigns_new_variants(self):
        self.assertEqual(
            choose_variant("DJI Mini 5 Pro", ["스탠다드", "플라이 모어"], "DJI 미니5 프로 플라이 모어 콤보"),
            "플라이 모어",
        )
        self.assertEqual(
            choose_variant("MacBook Air M4", ["13인치", "15인치"], "맥북에어 M4 15인치"),
            "15인치",
        )
        self.assertEqual(
            choose_variant(
                "Apple Watch Series 10",
                ["42mm GPS", "42mm Cellular", "46mm GPS", "46mm Cellular"],
                "애플워치10 46mm 셀룰러",
            ),
            "46mm Cellular",
        )

    def test_rtx_laptop_stays_excluded(self):
        product = {"brand": "NVIDIA", "model": "RTX 4080", "variant": "16GB"}
        self.assertFalse(comparable(product, "RTX 4080 노트북", None, 2_000_000))

    def test_rtx_laptop_in_description_stays_excluded(self):
        product = {"brand": "NVIDIA", "model": "RTX 4090", "variant": "24GB"}
        self.assertFalse(comparable(product, "RTX 4090", "게이밍 노트북에서 분리한 GPU", 3_000_000))

    def test_rtx_memory_mismatch_stays_excluded(self):
        product = {"brand": "NVIDIA", "model": "RTX 4090", "variant": "24GB"}
        self.assertFalse(comparable(product, "RTX 4090 20GB 내용 필독", None, 3_000_000))

    def test_single_capacity_and_no_burn_in_wording(self):
        self.assertEqual(choose_variant("Galaxy S22", ["256GB"], "갤럭시 S22 무잔상"), "256GB")
        product = {"brand": "Samsung", "model": "Galaxy S22", "variant": "256GB"}
        self.assertTrue(comparable(product, "갤럭시 S22 256GB 무잔상", None, 280_000))

    def test_terabyte_capacity_before_korean_text(self):
        self.assertEqual(capacity("갤럭시 S23 울트라 1TB 그린"), "1TB")
        self.assertEqual(capacity("갤럭시 S23 울트라 1테라 S급"), "1TB")

    def test_active_sold_overlap_is_recorded_and_not_imported_as_sold(self):
        item = {
            "sequence": 123,
            "title": "캐논 R10 바디",
            "price_krw": 800_000,
            "listing_url": "https://web.joongna.com/product/123",
            "sorted_at": "2026-09-20 12:00:00",
        }
        raw = {
            "run_id": "overlap-fixture",
            "fetched_at": "2026-09-20T12:00:00+09:00",
            "queries": [{
                "model": "Canon R10",
                "joongna": {
                    "fetched_at": "2026-09-20T12:00:00+09:00",
                    "available_listings": [item],
                    "sold_price_history": {"listings": [item]},
                },
                "bunjang": {"listings": []},
            }],
        }
        catalog = {"products": [{"brand": "Canon", "model": "Canon R10", "variant": "바디"}]}
        result = normalize(raw, catalog)
        self.assertEqual([listing["state"] for listing in result["listings"]], ["active"])
        self.assertEqual(result["quality_issues"][0]["overlap_count"], 1)

    def test_non_overlapping_sold_listing_remains_available_for_history(self):
        sold = {
            "sequence": 456,
            "title": "캐논 R10 바디",
            "price_krw": 700_000,
            "listing_url": "https://web.joongna.com/product/456",
            "sorted_at": "2026-09-10 12:00:00",
        }
        raw = {
            "run_id": "sold-fixture",
            "fetched_at": "2026-09-20T12:00:00+09:00",
            "queries": [{
                "model": "Canon R10",
                "joongna": {
                    "fetched_at": "2026-09-20T12:00:00+09:00",
                    "available_listings": [],
                    "sold_price_history": {"listings": [sold]},
                },
                "bunjang": {"listings": []},
            }],
        }
        catalog = {"products": [{"brand": "Canon", "model": "Canon R10", "variant": "바디"}]}
        result = normalize(raw, catalog)
        self.assertEqual([listing["state"] for listing in result["listings"]], ["sold"])
        self.assertEqual(result["quality_issues"], [])



class NormalizeV2Test(unittest.TestCase):
    CATALOG = {"products": [{"brand": "Sony", "model": "Sony a7 IV", "variant": "바디"}]}

    def raw(self, joongna_items, bunjang_items):
        def response(items):
            return {"page_observed_at": "2026-10-09T06:00:00.000Z", "listings": items}

        return {
            "schema_version": 2, "run_id": "v2-fixture", "fetched_at": "2026-10-09T06:00:00.000Z",
            "queries": [{
                "model": "Sony a7 IV",
                "joongna": {"response": response(joongna_items)},
                "bunjang": {"response": response(bunjang_items)},
            }],
        }

    def item(self, marketplace, listing_id, title, price, seller, **extra):
        return {
            "marketplace": marketplace, "listing_id": listing_id, "title": title, "price_krw": price,
            "status": "on_sale", "seller_id": seller, "description": None,
            "listing_url": f"https://example.test/{marketplace}/{listing_id}", **extra,
        }

    def test_seller_safety_comes_from_joongna_evidence_only(self):
        evidence = {
            "status": "available", "checked_at": "2026-10-09T06:00:01.000Z",
            "source_metrics": {"safeTradeCount": 3},
            "safe_trade_count": {"value": 3, "status": "available", "source_field": "safeTradeCount"},
        }
        bunjang_evidence = {
            "status": "available", "source_metrics": {"salesCount": 52},
            "safe_trade_count": {"value": None, "status": "unavailable", "reason": "equivalence_unverified"},
        }
        raw = self.raw(
            [self.item("joongna", "1", "소니 a7m4 바디", 1_700_000, "10", source_dates={"sortDate": "2026-10-09 14:00:00"}, seller_evidence=evidence)],
            [self.item("bunjang", "2", "소니 A7M4 바디", 1_650_000, "20", updated_at="2026-10-08T01:00:00Z", seller_evidence=bunjang_evidence)],
        )
        result = normalize_v2(raw, self.CATALOG)
        listings = {item["marketplace"]: item for item in result["listings"]}
        self.assertEqual(listings["joongna"]["updated_at"], "2026-10-09T14:00:00+09:00")
        checks = {item["marketplace"]: item for item in result["seller_safety_checks"]}
        self.assertEqual(checks["joongna"]["verification_status"], "verified")
        self.assertEqual(checks["joongna"]["safe_trade_count"], 3)
        self.assertEqual(checks["bunjang"]["verification_status"], "unavailable")
        self.assertIsNone(checks["bunjang"]["safe_trade_count"])

    def test_v2_drops_non_active_accessories_and_cheap_listings(self):
        raw = self.raw(
            [
                self.item("joongna", "3", "소니 a7m4 바디", 2_000, "10", source_dates={"sortDate": "2026-10-09 14:00:00"}),
                self.item("joongna", "4", "소니 a7m4 케이스", 50_000, "10", source_dates={"sortDate": "2026-10-09 14:00:00"}),
                {**self.item("joongna", "5", "소니 a7m4 바디", 1_700_000, "10"), "status": "sold"},
            ],
            [],
        )
        self.assertEqual(normalize_v2(raw, self.CATALOG)["listings"], [])


def phone_products(model, variants):
    return [{"brand": "Apple", "model": model, "variant": value} for value in variants]


class TierTest(unittest.TestCase):
    def setUp(self):
        capacities = ["128GB", "256GB", "512GB", UNKNOWN_CAPACITY_VARIANT, DEFECT_VARIANT]
        self.products = {
            "iPhone 16": phone_products("iPhone 16", capacities),
            "iPhone 16 Pro": phone_products("iPhone 16 Pro", capacities[:3] + ["1TB"] + capacities[3:]),
            "iPhone 16 Pro Max": phone_products("iPhone 16 Pro Max", ["256GB", "512GB", "1TB"] + capacities[3:]),
        }

    def variant(self, title, description=None, price=700_000, query="iPhone 16"):
        product = classify(query, title, description, price, self.products)
        return product and (product["model"], product["variant"])

    def test_other_model_moves_instead_of_dropping(self):
        self.assertEqual(self.variant("아이폰 16 프로 256GB"), ("iPhone 16 Pro", "256GB"))
        self.assertEqual(self.variant("아이폰16 프맥 512"), ("iPhone 16 Pro Max", "512GB"))
        self.assertEqual(self.variant("아이폰 16 프로맥스 1테라"), ("iPhone 16 Pro Max", "1TB"))

    def test_defect_goes_to_its_own_tier(self):
        self.assertEqual(self.variant("아이폰 16 액정 깨짐 256GB"), ("iPhone 16", DEFECT_VARIANT))
        self.assertEqual(self.variant("아이폰 16 부품용", price=120_000), ("iPhone 16", DEFECT_VARIANT))
        self.assertIsNone(self.variant("아이폰 16 부품용", price=90_000))
        for body in ("뒷판 파손 있어요", "미세 잔상이 있어 저렴하게 판매 합니다", "번인현상이 있네요", "망원 카메라에 실금이 있습니다"):
            with self.subTest(body=body):
                self.assertEqual(self.variant("아이폰 16 256GB", body), ("iPhone 16", DEFECT_VARIANT))

    def test_denied_defect_in_body_is_not_defect(self):
        for body in (
            "고장 없음", "파손 없이 깨끗합니다", "무잔상 무번인", "잔상X 번인X", "노파손", "침수 이력 없습니다",
            "무상 A/S는 액정파손/외관훼손 제외", "※ 파손 / 침수 / 사용자과실 및", "분실 도난 침수폰 일절 취급하지 않습니다",
            "B급 : 액정 약 잔상 있거나 기스 있고", "택배거래시 파손면책 동의하시면 가능", "✅특S급 : [ 찍힘❌ / 잔상❌ ]",
        ):
            with self.subTest(body=body):
                self.assertFalse(mentions_defect(body, body=True))
                self.assertEqual(self.variant("아이폰 16 256GB", body), ("iPhone 16", "256GB"))

    def test_extra_defect_words_in_title(self):
        for title in (
            "아이폰 16 256GB 부품용", "갤럭시 S24 부품 기기", "아이폰 15 작동 불가", "갤럭시 S23 전원 안 켜짐",
            "맥북 부팅 불가", "아이패드 먹통", "갤럭시 S24 울트라 작은 불량화소", "아이폰 14 액정 크랙",
        ):
            with self.subTest(title=title):
                self.assertTrue(mentions_defect(title))

    def test_extra_defect_words_keep_normal_titles(self):
        for title in (
            "아이폰 16 256GB 불량 없음", "갤럭시 S24 무불량", "아이폰 16프로맥스 정상해지 불량확인완료",
            "아이폰 15 크랙 없음", "갤럭시 S24 초기불량 교환 가능", "아이폰 16 풀박스 S급", "전원 안정적인 정상 작동",
        ):
            with self.subTest(title=title):
                self.assertFalse(mentions_defect(title))

    def test_extra_defect_words_in_body(self):
        self.assertTrue(mentions_defect("전원이 안 켜지고 작동 불가 상태입니다", body=True))
        self.assertTrue(mentions_defect("부팅 불가라서 부품 기기로 판매합니다", body=True))
        for body in ("최신 부품만 사용합니다", "초기불량 수령 후 7일 이내 접수 가능", "불량이면 어떻게 하나요", "작동 불가 시 환불 가능"):
            with self.subTest(body=body):
                self.assertFalse(mentions_defect(body, body=True))

    def test_box_only_listing_is_dropped(self):
        self.assertIsNone(self.variant("아이폰 16 256GB 박스 만"))
        self.assertIsNone(self.variant("아이폰 16 256GB 빈 박스"))

    def test_capacity_from_body_or_unknown(self):
        self.assertEqual(self.variant("아이폰 16 블랙 S급", "용량은 256GB 입니다"), ("iPhone 16", "256GB"))
        self.assertEqual(self.variant("아이폰 16 블랙 S급", "128GB 256GB 512GB 재고 있음"), ("iPhone 16", UNKNOWN_CAPACITY_VARIANT))
        self.assertEqual(self.variant("아이폰 16 블랙 S급"), ("iPhone 16", UNKNOWN_CAPACITY_VARIANT))
        self.assertIsNone(body_capacity("가격 256,000원"))

    def test_non_listing_words_still_dropped(self):
        self.assertIsNone(self.variant("아이폰 16 삽니다"))
        self.assertIsNone(self.variant("아이폰 16 케이스 일괄"))


class AddedGadgetTest(unittest.TestCase):
    def test_separates_nearby_gadgets(self):
        rejected = [
            ("AirPods 4", "에어팟4 노이즈캔슬링 미개봉"),
            ("AirPods 4", "에어팟 4 ANC"),
            ("Galaxy Tab S10", "갤럭시탭 S10 울트라 256"),
            ("Galaxy Tab S10", "갤럭시탭 S10+ 와이파이"),
            ("Galaxy Watch 8", "갤럭시워치8 클래식 46mm"),
            ("PlayStation 5", "플스5 프로 2TB"),
            ("Meta Quest 3", "메타 퀘스트3S 128"),
            ("RTX 4070", "RTX 4070 SUPER 12GB"),
            ("RTX 4070 Super", "RTX 4070 Ti SUPER 16GB"),
            ("Sony WH-1000XM5", "소니 WF-1000XM5 이어폰"),
            ("Galaxy Tab S10", "갤럭시 탭 S10 Lite 128GB"),
            ("iPhone 17", "아이폰 17에어 256기가"),
        ]
        for model, title in rejected:
            with self.subTest(model=model, title=title):
                self.assertFalse(model_matches(model, title))
        accepted = [
            ("Mac mini M4", "맥미니 M4 Pro 24GB"),
            ("AirPods 4 ANC", "에어팟4 노이즈캔슬링 미개봉"),
            ("AirPods Pro 2", "에어팟 프로2 C타입"),
            ("Galaxy Tab S10 Ultra", "갤럭시탭 S10 울트라 256"),
            ("RTX 4070 Super", "RTX 4070 슈퍼 12GB"),
            ("RTX 4070 Ti Super", "RTX 4070 Ti SUPER 16GB"),
            ("Nintendo Switch 2", "닌텐도 스위치2 마리오카트 세트"),
        ]
        for model, title in accepted:
            with self.subTest(model=model, title=title):
                self.assertTrue(model_matches(model, title))

    def test_gadget_variants(self):
        self.assertEqual(choose_variant("iPad Pro M4", ["11인치", "13인치"], "아이패드 프로 M4 13인치 256 셀룰러"), "13인치")
        self.assertEqual(choose_variant("iPad Air M3", ["11인치", "13인치"], "아이패드에어 m3 11 와이파이"), "11인치")
        self.assertEqual(choose_variant("PlayStation 5", ["디스크", "디지털"], "플스5 슬림 디지털 에디션"), "디지털")
        self.assertEqual(choose_variant("Mac mini M4", ["M4", "M4 Pro"], "맥미니 M4 프로 24GB"), "M4 Pro")

    def test_airpods_single_side_dropped(self):
        product = {"brand": "Apple", "model": "AirPods Pro 2", "variant": "기본"}
        self.assertTrue(comparable(product, "에어팟 프로2 C타입 풀박스", None, 120_000))
        self.assertTrue(comparable(product, "에어팟 프로2", None, 60_000))
        for title in ("에어팟 프로2 왼쪽 유닛", "에어팟프로2 오른쪽", "에어팟 프로2 충전케이스 단품", "에어팟 프로2 본체만"):
            with self.subTest(title=title):
                self.assertFalse(comparable(product, title, None, 80_000))
        self.assertFalse(comparable(product, "에어팟 프로2", None, 40_000))

    def test_wanted_ads_and_game_editions_dropped(self):
        quest = {"brand": "Meta", "model": "Meta Quest 3", "variant": "기본"}
        self.assertFalse(comparable(quest, "메타 퀘스트 3 VR 구매글", None, 500_000))
        ps5 = {"brand": "SONY", "model": "PlayStation 5", "variant": "디스크"}
        self.assertFalse(comparable(ps5, "PS5 파이널판타지 레조넌스 컬렉터스 한정판", None, 330_000))
        self.assertTrue(comparable(ps5, "PS5 슬림 디스크 풀박스", None, 450_000))


class CatalogRegressionTest(unittest.TestCase):
    def test_all_queries_and_variants(self):
        products = defaultdict(list)
        inactive = set()
        for item in json.loads(refresh.CATALOG.read_text())["products"]:
            if item.get("active", True):
                products[item["model"]].append(item)
            else:
                inactive.add(item["model"])
        self.assertEqual(inactive, {"iPhone 17 Plus", "Galaxy Tab S10"})
        queries = json.loads((refresh.ROOT / "config/search-queries.json").read_text())["queries"]
        self.assertEqual(set(products), {q["model"] for q in queries})
        for query in queries:
            model, word = query["model"], query["search_word"]
            for item in products[model]:
                with self.subTest(model=model, variant=item["variant"]):
                    title = f"{word} {item['variant']}"
                    self.assertEqual(classify(model, title, None, 4_000_000, products), item)
                    if refresh.minimum_price(item) < 100_000:
                        self.assertLessEqual(query["min_price_krw"], refresh.minimum_price(item))

    def test_historical_titles(self):
        for title in (None, "", "   "):
            self.assertTrue(valid("Galaxy S22", "256GB", title))
        for text in (
            "(구매)", "구매 합니다", "구매합니다", "구매하고 싶습니다", "구입해봅니다", "구매해요", "구매원합니다",
            "구매", "구입", "구함", "삽니다", "매입", "교신", "추가금 드려요", "→", "사기조심", "사기 주의", "사기꾼",
            "번호이동", "신규가입", "기기변경", "기변 특가", "선약", "공시지원", "요금제 조건", "재고정리", "선착순 한정판매",
            "헤드밴드", "헤어밴드", "매직키보드", "배터리그립", "세로그립", "수중하우징", "하우징", "노티캠", "필터세트",
            "액션팟", "포켓포토프린터", "포토프린터", "악세사리", "액세서리", "S펜", "에스펜", "망원 렌즈 키트",
            "애플펜슬", "애플펜스", "박스만", "공박스", "박스", "핫토이", "피규어",
        ):
            with self.subTest(text=text):
                self.assertFalse(valid("iPhone 16", "256GB", "아이폰16 " + text))
        for text in (
            "정품 구매 후 사용", "2025년 10월 구매", "공홈 구매", "풀박스", "미개봉 박스",
            "256GB 기변용 판매", "256GB 기변으로 판매합니다", "256GB 본체+박스", "256GB + 액세서리 증정",
        ):
            self.assertTrue(valid("iPhone 16", "256GB", "아이폰16 " + text), text)
        for text in ("포탈", "플레이스테이션 포탈", "VR2", "PSVR2", "콜렉터", "컬렉터", "브레이서BOX", "타이틀", "한정판"):
            self.assertFalse(valid("PlayStation 5", "디스크", "PS5 " + text), text)
        self.assertTrue(valid("Nintendo Switch OLED", "본체", "닌텐도 스위치 OLED 본체 한정판 풀박스"))

    def test_earbud_case_and_sets(self):
        for model, title in (("AirPods Pro 2", "에어팟 프로2 본체 (8핀, A2700)"), ("AirPods 4", "에어팟4 본체"),
                             ("AirPods Pro 3", "에어팟 프로3 (8핀) 본체"), ("Galaxy Buds4 Pro", "버즈4 프로 본체만")):
            self.assertFalse(valid(model, "완제품", title), title)
        for text in ("+양쪽", "유닛 포함", "양쪽 포함", "풀구성", "미개봉", "완제품"):
            self.assertTrue(valid("AirPods 4", "기본", "에어팟4 본체 " + text), text)
        for text in ("노캔x", "노캔 x", "노캔미지원", "일반"):
            self.assertFalse(valid("AirPods 4 ANC", "기본", "에어팟4 " + text), text)

    def test_model_boundaries(self):
        for model, title in (
            ("Fujifilm X-M5", "wf-100xm5"), ("Fujifilm X-M5", "소니 WH-1000XM5 헤드폰"),
            ("Fujifilm X100VI", "rx100vii"), ("Galaxy S22", "갤럭시 OS 22.2"), ("OM System TG-7", "PowerShot G7X"),
            ("Sony a7R VI", "소니 a7R V"), ("Sony a7R VI", "ILCE-7RM5 a7r6"), ("Sony a7R V", "a7R VI"),
            ("iPhone 18 Pro", "아이폰18 프로 맥스"), ("Galaxy Z Fold8", "폴드8 울트라"), ("Galaxy Tab S11", "탭 S11 울트라"),
            ("Galaxy Watch Ultra", "갤럭시워치 울트라2"), ("ROG Ally X", "ROG Xbox Ally X"), ("AirPods Max", "에어팟 맥스2"),
            ("Sony ZV-E10 II", "소니 ZV-E10"), ("Sony FX3", "소니 FX30"), ("Steam Deck LCD", "스팀덱 OLED"),
            ("MacBook Pro M4", "맥북프로 M4 Pro"), ("Galaxy Tab S10 FE", "갤럭시탭 S10 FE+"),
        ):
            self.assertFalse(valid(model, "기본", title), (model, title))
        for text in ("삼성케어플러스", "애플케어플러스", "케어플러스", "LG U+", "LGU+", "유플러스", "U+"):
            self.assertFalse(model_matches("Galaxy S25+", "갤럭시 S25 " + text), text)
            self.assertTrue(model_matches("Galaxy S25", "갤럭시 S25 " + text), text)
            self.assertTrue(model_matches("Galaxy S25+", "갤럭시 S25+ " + text), text)
        for model, title in (("Fujifilm X-M5", "후지필름 X-M5 바디"), ("OM System TG-7", "OM SYSTEM TG-7"),
                             ("GoPro MISSION 1 PRO", "고프로 미션1 프로"), ("Sony ZV-E10 II", "ZV-E10M2")):
            self.assertTrue(valid(model, "바디", title), title)

    def test_defect_context(self):
        for text in ("잠금", "아이클라우드 잠금", "분실 잠금", "MDM 잠금", "화면 잠금", "내부X", "내부 x", "내부 화면 X",
                     "내부화면 불량", "화면멍", "멍 있음", "멍있음", "액정 줄", "화면 줄", "세로줄", "가로줄", "하자 있음", "하자 조금", "액정멍"):
            title = "아이폰16 " + text
            self.assertTrue(mentions_defect(title), text)
            self.assertFalse(valid("iPhone 16", "256GB", title), text)
            self.assertTrue(valid("iPhone 16", DEFECT_VARIANT, title), text)
        for text in ("고장X", "고장x", "파손 없음", "파손없이", "잔상없음", "번인 없음", "멍 없음", "하자 없음", "하자x", "파손보험"):
            title = "아이폰16 " + text
            self.assertTrue(valid("iPhone 16", "256GB", title), text)
            self.assertFalse(valid("iPhone 16", DEFECT_VARIANT, title), text)
        self.assertTrue(mentions_defect("구매 후 잔상은 없으나 뒷판 파손이 있어요", body=True))
        self.assertTrue(mentions_defect("애케플 파손보험 가입, 액정 파손"))
        self.assertTrue(valid("iPhone 16", DEFECT_VARIANT, "아이폰 16 256GB"))

    def test_gpu_and_storage(self):
        for model, sizes in (("RTX 5060 Ti", ["8GB", "16GB"]), ("RTX 4060 Ti", ["8GB", "16GB"]),
                             ("RTX 3060", ["8GB", "12GB"]), ("RTX 3080", ["10GB", "12GB"])):
            for size in sizes:
                self.assertEqual(choose_variant(model, sizes, f"{model} {size}"), size)
            self.assertIsNone(choose_variant(model, sizes, model + " 24GB"))
        self.assertEqual(choose_variant("RTX 3080", ["10GB", "12GB"], "RTX 3080"), "10GB")
        self.assertEqual(body_capacity("64기가"), "64GB")
        for base in ("RTX 4060", "RTX 3060", "RTX 3070", "RTX 5060", "RTX 4070", "RTX 4080"):
            for suffix in (" Ti", " Super"):
                self.assertFalse(model_matches(base, base + suffix))
        for text in ("급", "성능", "동급", "=rtx", "대체", "노트북", "랩탑", "타이탄", "Flow Z13", "XG Mobile", "Ultra9", "i9", "i7", "HX",
                     "게이밍노트북", "조립PC", "컴퓨터 본체", "본체+", "모니터 포함"):
            self.assertFalse(valid("RTX 5070 Ti", "16GB", "RTX 5070 Ti " + text), text)
        self.assertFalse(valid("RTX 5070 Ti", "16GB", "RX 9070 XT (RTX 5070 Ti급)"))

    def test_cli_scrubs_with_or_without_salt(self):
        for salt in (b"test", refresh.seller_privacy.SaltMissing()):
            item = {"marketplace": "joongna", "seller_external_id": "12345", "seller_name": "private-name",
                    "raw": {"source_item": {"seller_id": "12345", "seller_name": "private-name"}}}
            payload = {"listings": [item], "seller_safety_checks": []}
            with patch.object(refresh.seller_privacy, "load_salt", side_effect=[salt]), \
                 patch.object(refresh, "normalize", return_value=payload), patch("sys.argv", ["cli", "raw", "out"]), \
                 patch.object(Path, "read_text", return_value="{}"), patch.object(Path, "mkdir"), \
                 patch.object(Path, "write_text") as write, patch("builtins.print"):
                refresh.main()
                self.assertNotIn("private-name", write.call_args.args[0])
                self.assertNotEqual(item["seller_external_id"], "12345")
                self.assertEqual(item["seller_external_id"], item["raw"]["source_item"]["seller_id"])
                if isinstance(salt, bytes):
                    self.assertEqual(item["seller_external_id"], refresh.seller_privacy.pseudonym(salt, "joongna", "12345"))


if __name__ == "__main__":
    unittest.main()
