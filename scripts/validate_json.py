#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import os
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "schemas"


@cache
def schema_registry() -> Registry:
    registry = Registry()
    for path in SCHEMAS.glob("*.json"):
        contents = load(path)
        registry = registry.with_resource(contents["$id"], Resource.from_contents(contents))
        registry = registry.with_resource(path.as_uri(), Resource.from_contents(contents))
    return registry


def load(path: Path) -> object:
    return json.loads(path.read_text())


@cache
def validator(schema_name: str) -> Draft202012Validator:
    return Draft202012Validator(
        load(SCHEMAS / schema_name), registry=schema_registry(), format_checker=FormatChecker()
    )


def validate(path: Path, schema_name: str) -> object:
    instance = load(path)
    errors = sorted(
        validator(schema_name).iter_errors(instance),
        key=lambda error: list(error.absolute_path),
    )
    if errors:
        for error in errors:
            location = ".".join(str(part) for part in error.absolute_path) or "$"
            print(f"{path.relative_to(ROOT)}:{location}: {error.message}", file=sys.stderr)
        raise SystemExit(1)
    return instance


def product_id(brand: str, model: str, variant: str) -> str:
    raw = "\x1f".join(part.strip().casefold() for part in (brand, model, variant))
    return f"product_{hashlib.sha256(raw.encode()).hexdigest()[:20]}"


def validate_catalog() -> None:
    path = ROOT / "data" / "catalog" / "products.json"
    catalog = validate(path, "product-catalog.schema.json")
    ids: set[str] = set()
    keys: set[tuple[str, str, str]] = set()
    for item in catalog["products"]:
        expected_id = product_id(item["brand"], item["model"], item["variant"])
        if item["id"] != expected_id:
            raise SystemExit(f"{path.relative_to(ROOT)}: 잘못된 상품 ID: {item['id']}")
        key = (item["brand"], item["model"], item["variant"])
        if item["id"] in ids or key in keys:
            raise SystemExit(f"{path.relative_to(ROOT)}: 중복 상품: {key}")
        ids.add(item["id"])
        keys.add(key)


def validate_import(path: Path) -> None:
    # 큰 매물 목록을 부모 프로세스로 다시 복사하지 않는다.
    validate(path, "listing-import.schema.json")


def main() -> None:
    parser = argparse.ArgumentParser(description="가격표와 수집 JSON 스키마 검사")
    parser.add_argument("--latest-only", action="store_true", help="날짜별 자료는 최신 파일만 검사")
    args = parser.parse_args()
    validate(ROOT / "config" / "pricing-rules.json", "pricing-rules.schema.json")
    validate_catalog()
    for directory, schema in [("raw", "mcp-refresh-raw.schema.json"), ("aggregates", "sold-average.schema.json")]:
        paths = sorted((ROOT / "data" / directory).glob("*.json"), key=lambda p: p.stem[-10:])
        for path in paths[-1:] if args.latest_only else paths:
            validate(path, schema)
    imports = sorted((ROOT / "data" / "imports").glob("*.json"))
    automatic = []
    for path in imports:
        if path.name.startswith("auto-"):
            automatic.append(path)
        elif path.name.startswith("legacy-"):
            validate(path, "legacy-price-guide.schema.json")
        else:
            validate_import(path)
    if args.latest_only or len(automatic) < 2:
        for path in automatic[-1:]:
            validate_import(path)
    else:
        with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
            list(pool.map(validate_import, automatic))
    dist = ROOT / "dist" / "data.json"
    payload = load(dist)
    schema = (
        "price-guide-export.schema.json"
        if payload.get("status") == "normalized"
        else "legacy-price-guide.schema.json"
    )
    validate(dist, schema)
    print("JSON Schema validation passed")


if __name__ == "__main__":
    main()
