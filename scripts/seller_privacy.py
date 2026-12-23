"""판매자 번호를 레포에 원문으로 남기지 않기 위한 가명 처리.

판매자 번호는 같은 판매자끼리 묶는 데만 쓰이므로, 비밀 솔트로 만든 HMAC-SHA256 앞 16자리로 바꾼다.
솔트는 레포 밖에 둔다: 환경변수 `FIVEFIVEFRIES_SALT`(GitHub Actions 시크릿) 또는 `~/.config/55fries/salt` 파일.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
from pathlib import Path

SALT_ENV = "FIVEFIVEFRIES_SALT"
SALT_FILE = Path.home() / ".config" / "55fries" / "salt"
LEGACY_SALT_ENV = "SALMANHANGA_SALT"
LEGACY_SALT_FILE = Path.home() / ".config" / "salmanhanga" / "salt"
STORE_URL = "https://web.joongna.com/store/"


class SaltMissing(RuntimeError):
    pass


def load_salt() -> bytes:
    value = os.environ.get(SALT_ENV, "").strip()
    if not value and SALT_FILE.is_file():
        value = SALT_FILE.read_text().strip()
    if not value:
        value = os.environ.get(LEGACY_SALT_ENV, "").strip()
    if not value and LEGACY_SALT_FILE.is_file():
        value = LEGACY_SALT_FILE.read_text().strip()
    if not value:
        raise SaltMissing(
            f"판매자 번호를 가리는 솔트가 없어요. 환경변수 {SALT_ENV} 또는 {SALT_FILE} 파일을 만들어 주세요. "
            "솔트 없이는 판매자 번호 원문이 파일에 남을 수 있어 저장을 중단해요."
        )
    return value.encode()


def pseudonym(salt: bytes, marketplace: str, seller_id: object) -> str:
    message = f"{marketplace}:{seller_id}".encode()
    return hmac.new(salt, message, hashlib.sha256).hexdigest()[:16]


def scrub_payload(payload: dict, salt: bytes) -> dict:
    """정규화된 payload(저장 직전)에서 판매자 번호 원문을 가명으로 바꾼다. payload를 직접 고치고 돌려준다."""
    for listing in payload.get("listings", []):
        marketplace = listing["marketplace"]
        seller = listing.get("seller_external_id")
        if seller is not None:
            listing["seller_external_id"] = pseudonym(salt, marketplace, seller)
        source_item = (listing.get("raw") or {}).get("source_item")
        if isinstance(source_item, dict):
            if source_item.get("seller_id") is not None:
                source_item["seller_id"] = pseudonym(salt, marketplace, source_item["seller_id"])
            for key in ("seller_name", "seller_error"):
                source_item.pop(key, None)
        listing["seller_name"] = None
    for check in payload.get("seller_safety_checks", []):
        marketplace = check["marketplace"]
        check["seller_external_id"] = pseudonym(salt, marketplace, check["seller_external_id"])
        url = check.get("source_url")
        if isinstance(url, str) and re.search(r"/(store|user|shop)/", url):
            check["source_url"] = None
        raw = check.get("raw")
        if isinstance(raw, dict):
            raw.pop("seller_error", None)
    return payload
