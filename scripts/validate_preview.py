#!/usr/bin/env python3
"""Read-only safety checks for the isolated Jusoor V3 preview."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "previews" / "v3-preview.html"
README = ROOT / "README.md"


def fail(message: str) -> None:
    print(f"FAIL: {message}")
    raise SystemExit(1)


def main() -> None:
    if not HTML.is_file():
        fail("index.html is missing")
    source = HTML.read_text(encoding="utf-8")
    readme = README.read_text(encoding="utf-8") if README.is_file() else ""

    required = {
        "Arabic RTL document": ('<html lang="ar" dir="rtl">', source),
        "V3 preview page title": ("V3 Preview", source),
        "visible preview warning": ("نسخة تطوير ومعاينة معزولة", source),
        "production database disabled": ("const sb = null;", source),
        "preview-specific local storage": ("jusoor_response_v3_preview", source),
        "README marks prototype status": ("معاينة V3", readme),
    }
    for label, (needle, haystack) in required.items():
        if needle not in haystack:
            fail(f"missing required safeguard: {label}")
        print(f"PASS: {label}")

    forbidden = [
        r"https://[a-z0-9-]+\.supabase\.co",
        r"SUPABASE_SERVICE_ROLE_KEY",
        r"service_role\s*[:=]",
        r"sb_secret_[A-Za-z0-9_-]+",
    ]
    for pattern in forbidden:
        if re.search(pattern, source, re.IGNORECASE):
            fail(f"possible production endpoint or privileged secret found: {pattern}")
    print("PASS: no production Supabase endpoint or privileged secret in preview HTML")

    scripts = re.findall(
        r"<script(?![^>]*\bsrc\s*=)[^>]*>(.*?)</script\s*>",
        source,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not scripts:
        fail("no inline JavaScript block found")
    for index, code in enumerate(scripts, start=1):
        result = subprocess.run(
            ["node", "--check", "--input-type=commonjs"],
            input=code,
            text=True,
            capture_output=True,
            check=False,
        )
        if result.returncode:
            print(result.stderr, file=sys.stderr)
            fail(f"inline JavaScript block {index} has a syntax error")
    print(f"PASS: JavaScript syntax ({len(scripts)} inline block(s))")
    print("V3 preview validation passed. This does not certify production readiness.")


if __name__ == "__main__":
    main()
