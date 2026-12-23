#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


BASE_URL = "https://main-api.joongna.com"
KEYCHAIN_ACCOUNT = "local"
KEYCHAIN_SERVICE = "com.55fries.joongna.session"
DEFAULT_MIN_PRICE = 100_000
ROOT = Path(__file__).resolve().parents[1]
SOLD_AVERAGES_DIR = ROOT / "data" / "aggregates"
DEFAULT_HEADERS = {
    "App-Version": "8.8.1",
    "Content-Type": "application/json",
    "Os-Type": "0",
    "Os-Version": "Android16",
    "scheme": "jnapp",
    "User-Agent": "55FRIES/1.0 (Joongna Android 8.8.1)",
}


def read_session() -> dict:
    result = subprocess.run(
        [
            "security",
            "find-generic-password",
            "-a",
            KEYCHAIN_ACCOUNT,
            "-s",
            KEYCHAIN_SERVICE,
            "-w",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def save_session(session: dict) -> None:
    # -X의 16진수 데이터는 인용부호나 개행을 명령으로 해석하지 않는다.
    encoded = json.dumps(session, separators=(",", ":")).encode().hex()
    subprocess.run(
        ["security", "-i"],
        input=f'add-generic-password -U -a {KEYCHAIN_ACCOUNT} -s {KEYCHAIN_SERVICE} '
              f'-l "55FRIES Joongna Session" -X {encoded}\n',
        text=True, check=True, capture_output=True,
    )
    if read_session() != session:
        raise RuntimeError("키체인에 갱신한 세션을 저장하지 못했습니다")


def send(method: str, path: str, token: str | None = None, payload: dict | None = None) -> dict:
    headers = dict(DEFAULT_HEADERS)
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=None if payload is None else json.dumps(payload, ensure_ascii=False).encode(),
        headers=headers,
        method=method,
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.load(response)


def refresh_session(session: dict) -> dict:
    refreshed = send(
        "POST",
        "/common/token/refresh",
        payload={
            "accessToken": session["accessToken"],
            "refreshToken": session["refreshToken"],
        },
    ).get("data")
    if not refreshed or not refreshed.get("accessToken"):
        raise RuntimeError("중고나라 토큰 갱신 응답이 비어 있습니다")
    session.update(refreshed)
    save_session(session)
    return session


def valid_session() -> dict:
    session = read_session()
    if session.get("accessTokenExpiration", 0) <= int(time.time()) + 60:
        session = refresh_session(session)
    return session


def api(method: str, path: str, payload: dict | None = None) -> dict:
    session = valid_session()
    try:
        response = send(method, path, session["accessToken"], payload)
    except urllib.error.HTTPError as error:
        error.close()
        if error.code not in (401, 403):
            raise
        session = refresh_session(session)
        response = send(method, path, session["accessToken"], payload)
    meta = response.get("meta", {})
    if meta.get("code") != 0:
        raise RuntimeError("중고나라 API 요청에 실패했습니다")
    return response


def keyword_payload(
    keyword: str,
    *,
    min_price: int | None,
    max_price: int | None,
    user_keyword_seq: int = 0,
    existing: dict | None = None,
    average: int | None = None,
) -> dict:
    min_price = DEFAULT_MIN_PRICE if min_price is None else min_price
    if min_price < DEFAULT_MIN_PRICE:
        raise ValueError(f"최저 가격은 {DEFAULT_MIN_PRICE:,}원 이상이어야 합니다")
    if max_price is not None and max_price < min_price:
        raise ValueError("최고 가격은 최저 가격보다 낮을 수 없습니다")
    if not re.search("[가-힣]", keyword):
        raise ValueError("한글이 포함된 키워드만 등록할 수 있습니다")
    if not average:
        raise ValueError("90일 판매완료 표본이 없어 알림을 변경하지 않습니다")
    cap = (average * 85 // 100) // 10_000 * 10_000
    if max_price is None:
        max_price = cap
    if max_price < min_price or max_price > cap or max_price % 10_000:
        raise ValueError(f"최고 가격은 {cap:,}원 이하, 최저 가격 이상인 1만 원 단위여야 합니다")
    payload = {
        "categoryName": None,
        "categorySeq": "0",
        "flawed": 0,
        "fullPackage": 0,
        "keywordLocation": [],
        "limitedEdition": 0,
        "productColor": "ZZZZZZ",
        "productCondition": 3,
        "productEndPrice": max_price,
        "productStartPrice": min_price,
        "productTradeType": 0,
        "tagKeywordName": keyword.strip(),
        "tagKeywordSeq": 0,
        "userKeywordSeq": user_keyword_seq,
        "userSeq": 0,
        "isKeywordDuplicateCheck": True,
    }
    if existing:
        changed = {"tagKeywordName", "productStartPrice", "productEndPrice", "userKeywordSeq"}
        for key in (payload.keys() & existing.keys()) - changed:
            payload[key] = existing[key]
    return payload


def print_json(value: object) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def alerts_by_keyword(items: list[dict]) -> dict[str, dict]:
    return {item["tagKeywordName"].casefold(): item for item in items}


def command_list(_: argparse.Namespace) -> None:
    response = api("GET", "/mypage/pushSetting/keyword")
    print_json(response["data"])


def command_validate(args: argparse.Namespace) -> None:
    response = api(
        "POST",
        "/mypage/pushSetting/validate/keyword",
        {"keyword": args.keyword.strip()},
    )
    print_json(response["data"])


def average_rows() -> list[dict]:
    paths = sorted(SOLD_AVERAGES_DIR.glob("sold-averages-*.json"))
    if not paths:
        raise ValueError("3개월 판매완료 평균 데이터가 없습니다")
    merged: dict[str, dict] = {}
    for path in paths[-30:]:
        data = json.loads(path.read_text())
        if data["window_days"] != 90:
            raise ValueError("90일 평균 데이터가 필요합니다")
        for row in data["rows"]:
            merged[row["model"]] = row
    return list(merged.values())


def average_for(keyword: str) -> int:
    matches = [row for row in average_rows() if keyword.strip().casefold() in
               {word.casefold() for word in [row["search_word"], *row["alert_keywords"]]}]
    if len(matches) != 1 or not matches[0]["sample_size"] or not matches[0]["average_price_krw"]:
        raise ValueError("키워드에 맞는 90일 판매완료 평균이 없어 변경하지 않습니다")
    return matches[0]["average_price_krw"]


def current_alerts() -> list[dict]:
    return api("GET", "/mypage/pushSetting/keyword")["data"]["keywordVOS"]


def save_alert(payload: dict, current: list[dict]) -> list[dict]:
    seq = payload["userKeywordSeq"]
    keyword = payload["tagKeywordName"].casefold()
    if any(item["tagKeywordName"].casefold() == keyword and item["userKeywordSeq"] != seq for item in current):
        raise ValueError("이미 등록된 키워드입니다")
    if seq:
        api("PUT", f"/mypage/pushSetting/keyword/{seq}", payload)
    else:
        api("POST", "/mypage/pushSetting/keywordRedeem", payload)
    after = current_alerts()
    saved = alerts_by_keyword(after).get(keyword)
    if (len(after) != len(current) + int(not seq) or not saved
            or (seq and saved["userKeywordSeq"] != seq)
            or any(saved.get(k) != payload[k] for k in ("productStartPrice", "productEndPrice"))):
        raise RuntimeError("변경 후 알림 개수 또는 가격 범위가 일치하지 않습니다")
    return after


def command_add(args: argparse.Namespace) -> None:
    payload = keyword_payload(args.keyword, min_price=args.min_price, max_price=args.max_price,
                              average=average_for(args.keyword))
    save_alert(payload, current_alerts())
    print_json({"keyword": args.keyword, "max_price": payload["productEndPrice"]})


def command_update(args: argparse.Namespace) -> None:
    average = average_for(args.keyword)
    current = current_alerts()
    item = next((row for row in current if row["userKeywordSeq"] == args.user_keyword_seq), None)
    if not item:
        raise ValueError("변경할 알림이 없습니다")
    payload = keyword_payload(
        args.keyword, existing=item, average=average, user_keyword_seq=args.user_keyword_seq,
        min_price=args.min_price if args.min_price is not None else max(DEFAULT_MIN_PRICE, item.get("productStartPrice") or 0),
        max_price=args.max_price if args.max_price is not None else item.get("productEndPrice"),
    )
    save_alert(payload, current)
    print_json({"keyword": args.keyword, "max_price": payload["productEndPrice"]})


def command_remove(args: argparse.Namespace) -> None:
    current = current_alerts()
    seq = args.user_keyword_seq
    if not any(item["userKeywordSeq"] == seq for item in current):
        raise ValueError("삭제할 알림이 없습니다")
    api("DELETE", f"/mypage/pushSetting/keyword/{seq}")
    after = current_alerts()
    if len(after) != len(current) - 1 or any(item["userKeywordSeq"] == seq for item in after):
        raise RuntimeError("삭제 후 알림 목록이 일치하지 않습니다")
    print_json({"removed": seq})


def command_sync_discounts(args: argparse.Namespace) -> None:
    rows = average_rows()
    current = current_alerts()
    updated, skipped = [], []
    for row in rows:
        maximum = row["alert_max_price_krw"]
        for keyword in row["alert_keywords"]:
            item = alerts_by_keyword(current).get(keyword.casefold())
            if not maximum or not row["sample_size"] or not row["average_price_krw"] or (not item and not args.add_missing):
                skipped.append(keyword)
                continue
            payload = keyword_payload(
                keyword, min_price=DEFAULT_MIN_PRICE, max_price=maximum, average=row["average_price_krw"],
                user_keyword_seq=item["userKeywordSeq"] if item else 0, existing=item,
            )
            if item and item.get("productStartPrice") == DEFAULT_MIN_PRICE and item.get("productEndPrice") == maximum:
                continue
            current = save_alert(payload, current)
            updated.append({"keyword": keyword, "max_price": maximum, "added": not item})
            time.sleep(2)
    print_json({"updated": updated, "skipped": skipped})


def add_price_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--min-price", type=int)
    parser.add_argument("--max-price", type=int)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="중고나라 키워드 알림 관리")
    subparsers = parser.add_subparsers(dest="command", required=True)

    list_parser = subparsers.add_parser("list", help="현재 알림 목록 조회")
    list_parser.set_defaults(handler=command_list)

    validate_parser = subparsers.add_parser("validate", help="키워드 등록 가능 여부 확인")
    validate_parser.add_argument("keyword")
    validate_parser.set_defaults(handler=command_validate)

    add_parser = subparsers.add_parser("add", help="새 알림 등록")
    add_parser.add_argument("keyword")
    add_price_arguments(add_parser)
    add_parser.set_defaults(handler=command_add)

    update_parser = subparsers.add_parser("update", help="기존 알림 수정")
    update_parser.add_argument("user_keyword_seq", type=int)
    update_parser.add_argument("keyword")
    add_price_arguments(update_parser)
    update_parser.set_defaults(handler=command_update)

    remove_parser = subparsers.add_parser("remove", help="기존 알림 삭제")
    remove_parser.add_argument("user_keyword_seq", type=int)
    remove_parser.set_defaults(handler=command_remove)

    sync_parser = subparsers.add_parser(
        "sync-discounts", help="3개월 판매완료 평균보다 15%% 낮은 상한으로 동기화"
    )
    sync_parser.add_argument("--add-missing", action="store_true")
    sync_parser.set_defaults(handler=command_sync_discounts)
    return parser


def main() -> None:
    try:
        args = build_parser().parse_args()
        args.handler(args)
    except subprocess.CalledProcessError as error:
        print(f"키체인 작업 실패 (종료 코드 {error.returncode})", file=sys.stderr)
        raise SystemExit(1) from None
    except (KeyError, json.JSONDecodeError):
        print("세션 또는 API 응답 형식이 올바르지 않습니다", file=sys.stderr)
        raise SystemExit(1) from None
    except (RuntimeError, ValueError, urllib.error.URLError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
