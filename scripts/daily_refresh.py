#!/usr/bin/env python3
"""매일 갱신: 직접 수집 → 정규화 → 90일 평균 → 오래된 스냅샷 정리. DB·사이트 빌드는 make가 맡는다."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import time
import urllib.error
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from collect_marketplaces import REQUEST_DELAY_SECONDS, bunjang_description, joongna_description, joongna_safe_trade_count  # noqa: E402
from seller_privacy import load_salt, pseudonym, scrub_payload  # noqa: E402
from normalize_mcp_refresh import CATALOG, DEFECT_VARIANT, UNKNOWN_CAPACITY_VARIANT, normalize  # noqa: E402

KST = timezone(timedelta(hours=9))
IMPORTS_DIR = ROOT / "data" / "imports"
AGGREGATES_DIR = ROOT / "data" / "aggregates"
RAW_DIR = ROOT / "var" / "raw"
AUTO_PREFIX = "auto-"
# 6개월 최저가(180일)를 계산할 수 있을 만큼만 스냅샷을 남긴다.
KEEP_IMPORT_DAYS = 190
KEEP_AGGREGATE_FILES = 30
# 모델·구성마다 싼 중고나라 매물부터 판매자 안전거래 횟수를 확인한다. 안전 판매자를 찾으면 멈춘다.
SAFETY_CHECKS_PER_PRODUCT = 10
# 사이트에 보이는 건 최저가라서 칸마다 싼 매물부터 본문을 확인한다(고장 문구, 제목에 없는 용량).
DETAIL_CHECKS = {"active": 6, "sold": 4}
DETAIL_CHECKS_UNKNOWN_CAPACITY = 12
DETAIL_ROUNDS = 3
# 중고나라 상품 페이지는 몰아서 부르면 한동안 403으로 막는다. 번개장터 API는 여유가 있다.
DETAIL_WORKERS = {"bunjang": 4, "joongna": 2}
BLOCKED_COOLDOWN_SECONDS = 60
BLOCKED_GIVE_UP = 6


def recent_checks(as_of: str) -> dict[str, dict]:
    # DB의 (seller_id, checked_at)는 회차별로 고유해야 한다. 캐시 수명은 최초 조회 시각 기준이다.
    now = datetime.fromisoformat(as_of)
    checks = {}
    for path in sorted(IMPORTS_DIR.glob("auto-*.json"), reverse=True)[:3]:
        for check in json.loads(path.read_text()).get("seller_safety_checks", []):
            if check["marketplace"] != "joongna" or check["verification_status"] != "verified":
                continue
            when = datetime.fromisoformat((check.get("raw") or {}).get("cached_checked_at", check["checked_at"]))
            if now - timedelta(days=7) <= when <= now:
                checks.setdefault(check["seller_external_id"], {**check, "checked_at": when.isoformat()})
    return {key: value for key, value in checks.items() if (value.get("safe_trade_count") or 0) >= 1}


def listing_order(listing: dict) -> tuple:
    return listing["price_krw"], listing.get("listing_url", "")


def attach_joongna_safety(payload: dict, *, salt: bytes | None = None, cache=None, counts=None) -> None:
    checked_at = payload["fetched_at"]
    if counts is None:
        counts = {}
    cached_dates = {}
    sellers = set()
    by_product: dict[tuple[str, str, str], list[dict]] = {}
    for listing in payload["listings"]:
        if listing["marketplace"] == "joongna" and listing["state"] == "active" and listing["seller_external_id"]:
            sellers.add(listing["seller_external_id"])
            by_product.setdefault((listing["brand"], listing["model"], listing["variant"]), []).append(listing)
    if cache and salt:
        for seller in sellers:
            check = cache.get(pseudonym(salt, "joongna", seller))
            if check:
                counts[seller] = check["safe_trade_count"]
                cached_dates[seller] = check["checked_at"]
    for listings in by_product.values():
        listings.sort(key=listing_order)
        for listing in listings[:SAFETY_CHECKS_PER_PRODUCT]:
            seller = listing["seller_external_id"]
            if seller not in counts:
                try:
                    counts[seller] = joongna_safe_trade_count(seller)
                except Exception as error:
                    print(f"안전거래 확인 실패: {type(error).__name__}", file=sys.stderr)
                    counts[seller] = None
            if counts[seller]:
                break
    # 확인 못 한 판매자는 기록하지 않는다. 예전에 확인한 횟수를 '확인불가'로 덮지 않기 위해서다.
    payload["seller_safety_checks"] = [
        {
            "marketplace": "joongna",
            "seller_external_id": seller,
            "checked_at": checked_at,
            "verification_status": "verified",
            "safe_trade_count": count,
            "source_url": f"https://web.joongna.com/store/{seller}",
            "raw": ({"cached_checked_at": cached_dates[seller]} if seller in cached_dates
                    else {"source_field": "safeTradeCount"}),
        }
        for seller, count in sorted(counts.items())
        if count is not None and seller in sellers
    ]
    zero = sum(1 for count in counts.values() if count == 0)
    print(f"중고나라 판매자 안전거래 확인: {len(payload['seller_safety_checks'])}명 (0회 {zero}명)")


class DetailFetcher:
    """403이 나면 그 마켓 요청을 모두 잠시 멈췄다가 다시 시도한다. 너무 자주 막히면 이번 회차엔 그 마켓을 포기한다."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.resume_at = {"bunjang": 0.0, "joongna": 0.0}
        self.blocked = Counter()
        self.failed = Counter()
        self.streak = Counter()

    def wait(self, marketplace: str) -> bool:
        while True:
            with self.lock:
                if self.streak[marketplace] >= BLOCKED_GIVE_UP:
                    return False
                delay = self.resume_at[marketplace] - time.monotonic()
            if delay <= 0:
                return True
            time.sleep(delay)

    def fetch(self, marketplace: str, external_id: str) -> str | None:
        for attempt in range(2):
            if not self.wait(marketplace):
                return None
            try:
                text = (bunjang_description if marketplace == "bunjang" else joongna_description)(external_id)
                with self.lock:
                    if self.streak[marketplace] < BLOCKED_GIVE_UP:
                        self.streak[marketplace] = 0
                if text is not None:
                    return text
                break
            except urllib.error.HTTPError as error:
                error.close()
                with self.lock:
                    if self.streak[marketplace] >= BLOCKED_GIVE_UP:
                        break
                    if error.code != 403:
                        self.streak[marketplace] = 0
                        break
                    self.blocked[marketplace] += 1
                    self.streak[marketplace] += 1
                    if self.streak[marketplace] >= BLOCKED_GIVE_UP:
                        print(f"{marketplace} 본문 요청이 계속 막혀 이번 회차엔 그만 읽습니다", file=sys.stderr)
                        break
                    self.resume_at[marketplace] = time.monotonic() + BLOCKED_COOLDOWN_SECONDS
            except Exception:
                break
            finally:
                time.sleep(REQUEST_DELAY_SECONDS)
        with self.lock:
            self.failed[marketplace] += 1
        return None

    def fetch_all(self, keys: list[tuple[str, str]]) -> dict[tuple[str, str], str]:
        def market(marketplace):
            wanted = [key for key in keys if key[0] == marketplace]
            with ThreadPoolExecutor(max_workers=DETAIL_WORKERS[marketplace]) as pool:
                texts = pool.map(lambda key: self.fetch(*key), wanted)
                return {key: text for key, text in zip(wanted, texts) if text is not None}

        with ThreadPoolExecutor(max_workers=2) as pool:
            return {k: v for batch in pool.map(market, DETAIL_WORKERS) for k, v in batch.items()}


def listing_key(item: dict) -> tuple[str, str]:
    return item["marketplace"], item["external_listing_id"]


def visible_keys(payload: dict) -> set[tuple[str, str]]:
    limits = json.loads((ROOT / "config/pricing-rules.json").read_text())
    safe = {(c["marketplace"], c["seller_external_id"]) for c in payload["seller_safety_checks"]
            if c["verification_status"] == "verified" and (c.get("safe_trade_count") or 0) >= limits["safe_trade_min_count"]}
    now = datetime.fromisoformat(payload["fetched_at"])
    cutoff = now - timedelta(days=limits["current_listing_max_age_days"])
    winners = {}
    for item in sorted(payload["listings"], key=listing_order):
        if item["state"] != "active" or not item.get("is_comparable", True):
            continue
        stamp = item.get("updated_at") or item.get("listed_at")
        if not stamp or not cutoff <= datetime.fromisoformat(stamp) <= now:
            continue
        group = item["brand"], item["model"], item["variant"]
        winners.setdefault((group, "current"), listing_key(item))
        if (item["marketplace"], item.get("seller_external_id")) in safe:
            winners.setdefault((group, "safe"), listing_key(item))
    return set(winners.values())


def normalize_with_descriptions(raw: dict, catalog: dict, *, salt: bytes | None = None) -> dict:
    """싼 매물의 본문을 읽고 다시 분류한다. 본문 때문에 칸이 바뀌면 새로 최저가가 된 매물도 읽는다."""
    descriptions: dict[tuple[str, str], str] = {}
    attempted: set[tuple[str, str]] = set()
    fetcher = DetailFetcher()
    payload = normalize(raw, catalog, descriptions)
    initial = {listing_key(item): item["variant"] for item in payload["listings"]}
    for _ in range(DETAIL_ROUNDS):
        groups: dict[tuple[str, str, str, str], list[dict]] = {}
        for listing in payload["listings"]:
            if listing["variant"] != DEFECT_VARIANT:
                groups.setdefault((listing["brand"], listing["model"], listing["variant"], listing["state"]), []).append(listing)
        wanted = []
        for (_, _, variant, state), listings in groups.items():
            limit = DETAIL_CHECKS_UNKNOWN_CAPACITY if variant == UNKNOWN_CAPACITY_VARIANT else DETAIL_CHECKS[state]
            listings.sort(key=listing_order)
            wanted += [
                (listing["marketplace"], listing["external_listing_id"])
                for listing in listings[:limit]
                if (listing["marketplace"], listing["external_listing_id"]) not in attempted
            ]
        if not wanted:
            break
        keys = list(dict.fromkeys(wanted))
        attempted.update(keys)
        descriptions.update(fetcher.fetch_all(keys))
        payload = normalize(raw, catalog, descriptions)
    if salt:
        cache = recent_checks(payload["fetched_at"])
        counts = {}
        retried = set()
        while True:
            attach_joongna_safety(payload, salt=salt, cache=cache, counts=counts)
            # 한 번 실패한 본문도 실제 최저가가 되면 한 번 더 확인한다.
            missing = visible_keys(payload) - descriptions.keys() - retried
            if not missing:
                break
            retried.update(missing)
            extra = fetcher.fetch_all(sorted(missing))
            if not extra:
                break
            descriptions.update(extra)
            payload = normalize(raw, catalog, descriptions)
    moved = Counter(item["variant"] for item in payload["listings"]
                    if listing_key(item) in initial and initial[listing_key(item)] != item["variant"])
    print(
        f"본문 확인: {len(descriptions)}건 · 이동 {sum(moved.values())}건 · 고장 {moved.get(DEFECT_VARIANT, 0)}건"
        f" · 용량 미확인 {moved.get(UNKNOWN_CAPACITY_VARIANT, 0)}건"
        f" · 못 읽음 {dict(fetcher.failed)} · 차단 {dict(fetcher.blocked)}"
    )
    return payload


def snapshot_date(path: Path, prefix: str) -> date | None:
    try:
        return date.fromisoformat(path.stem.removeprefix(prefix))
    except ValueError:
        return None


def prune(today: date) -> None:
    for path in IMPORTS_DIR.glob(f"{AUTO_PREFIX}*.json"):
        day = snapshot_date(path, AUTO_PREFIX)
        if day and (today - day).days > KEEP_IMPORT_DAYS:
            path.unlink()
            print(f"정리: {path.relative_to(ROOT)}")
    aggregates = sorted(
        (path for path in AGGREGATES_DIR.glob("sold-averages-*.json") if snapshot_date(path, "sold-averages-")),
        key=lambda path: path.name,
    )
    for path in aggregates[:-KEEP_AGGREGATE_FILES]:
        path.unlink()
        print(f"정리: {path.relative_to(ROOT)}")


def run(*args: str) -> None:
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="55FRIES 일일 갱신")
    parser.add_argument("--days", type=int, default=25, help="수집 기간(첫 실행은 180으로 6개월치 판매완료를 채움)")
    parser.add_argument("--joongna-pages", type=int, default=10)
    parser.add_argument("--bunjang-pages", type=int, default=5)
    parser.add_argument("--skip-averages", action="store_true", help="90일 평균 갱신 생략")
    args = parser.parse_args()

    today = datetime.now(KST).date()
    run_id = f"{AUTO_PREFIX}{today.isoformat()}"
    raw_path = RAW_DIR / f"{run_id}.json"
    run(
        "scripts/collect_marketplaces.py", str(raw_path), "--run-id", run_id,
        "--days", str(args.days),
        "--joongna-pages", str(args.joongna_pages),
        "--bunjang-pages", str(args.bunjang_pages),
    )
    salt = load_salt()
    payload = normalize_with_descriptions(json.loads(raw_path.read_text()), json.loads(CATALOG.read_text()), salt=salt)
    # 안전거래 확인에는 원래 번호가 필요하니 확인이 끝난 뒤, 파일로 쓰기 직전에 가린다.
    scrub_payload(payload, salt)
    import_path = IMPORTS_DIR / f"{run_id}.json"
    import_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"정규화: {import_path.relative_to(ROOT)} · 매물 {len(payload['listings'])}건")
    if not args.skip_averages:
        run("scripts/refresh_sold_averages.py")
    prune(today)


if __name__ == "__main__":
    main()
