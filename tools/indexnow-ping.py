#!/usr/bin/env python3
"""Gui URL trang cong khai len IndexNow (Bing/Yandex/...).

Can env:
  INDEXNOW_KEY   khoa IndexNow (trung khoa app phuc vu o /<khoa>.txt)
  APP_BASE_URL   domain production, vd https://example.com

Mac dinh chi in payload (dry-run); them --submit moi gui that
POST https://api.indexnow.org/indexnow.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from urllib.parse import urlparse

# Trang cong khai (dong bo voi PUBLIC_PAGES trong app/seo.py);
# giu danh sach o day de tool chay stdlib, khong can cai FastAPI.
PUBLIC_ROUTES = [
    "/",
    "/vocabulary",
    "/grammar",
    "/foundations",
    "/lookup",
    "/kana",
    "/kanji",
    "/ranking",
    "/privacy-policy",
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--submit", action="store_true", help="gui that (mac dinh dry-run)")
    args = parser.parse_args()

    key = os.environ.get("INDEXNOW_KEY", "").strip()
    base = os.environ.get("APP_BASE_URL", "").strip().rstrip("/")
    if not key or not base or "localhost" in base:
        print("Thieu INDEXNOW_KEY hoac APP_BASE_URL production.", file=sys.stderr)
        return 2

    host = urlparse(base).netloc
    urls = [base + ("/" if route == "/" else route) for route in PUBLIC_ROUTES]
    payload = {
        "host": host,
        "key": key,
        "keyLocation": f"{base}/{key}.txt",
        "urlList": urls,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    if not args.submit:
        print("Dry-run: them --submit de gui that.")
        return 0

    request = urllib.request.Request(
        "https://api.indexnow.org/indexnow",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        print(f"IndexNow HTTP {response.status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
