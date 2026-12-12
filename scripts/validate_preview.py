#!/usr/bin/env python3
"""Safety and structure checks for the remote-only Jusoor registration prototype."""
from __future__ import annotations

import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "index.html"
README = ROOT / "README.md"


def fail(message: str) -> None:
    print(f"FAIL: {message}")
    raise SystemExit(1)


class FormParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()
        self.form_ids: set[str] = set()
        self.input_names: set[str] = set()
        self.labels: list[str] = []
        self._label_depth = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        values = dict(attrs)
        if values.get("id"):
            self.ids.add(values["id"])
        if tag == "form" and values.get("id"):
            self.form_ids.add(values["id"])
        if tag in {"input", "select", "textarea"} and values.get("name"):
            self.input_names.add(values["name"])
        if tag == "label":
            self._label_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag == "label" and self._label_depth:
            self._label_depth -= 1


def main() -> None:
    if not HTML.is_file():
        fail("index.html is missing")
    source = HTML.read_text(encoding="utf-8")
    readme = README.read_text(encoding="utf-8")
    parser = FormParser()
    parser.feed(source)

    checks = {
        "Arabic RTL document": '<html lang="ar" dir="rtl">' in source,
        "remote registration form exists": "registrationForm" in parser.form_ids,
        "required applicant fields exist": {"fullName", "phone", "governorate", "district", "household"} <= parser.ids,
        "needs selection exists": "needs" in parser.input_names,
        "consent control exists": "consent" in parser.ids,
        "mobile touch targets are at least 44px": "min-height:48px" in source and "min-height:47px" in source,
        "clear disconnected preview notice exists": "معاينة تطوير غير متصلة" in source,
        "no false submission receipt": "لم تُرسل أي بيانات" in source and "لا يُعد هذا النموذج تسجيلًا فعليًا" in source,
        "no legacy donor/field/log navigation": all(x not in source for x in ['data-tab="donor"', 'data-tab="field"', 'data-tab="log"']),
        "no browser local persistence": "localStorage" not in source and "indexedDB" not in source,
        "no browser database/API connection": not re.search(r"\bfetch\s*\(|XMLHttpRequest|supabase", source, re.I),
        "no service worker registration": "serviceWorker.register" not in source,
        "no precise GPS collection": "geolocation" not in source and "GPS" not in source,
        "no identity document upload": 'type="file"' not in source,
        "README states disconnected prototype": "نموذج واجهة تطوير غير متصل" in readme,
        "legacy V3 is archived": (ROOT / "legacy-v3-preview.html").is_file(),
    }
    for label, passed in checks.items():
        if not passed:
            fail(f"missing or violated safeguard: {label}")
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
    print("PASS: no production endpoint or privileged secret in registration HTML")

    scripts = re.findall(
        r"<script(?![^>]*\bsrc\s*=)[^>]*>(.*?)</script\s*>",
        source,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if len(scripts) != 1:
        fail(f"expected one small inline validation script, found {len(scripts)}")
    result = subprocess.run(
        ["node", "--check", "--input-type=commonjs"],
        input=scripts[0], text=True, capture_output=True, check=False,
    )
    if result.returncode:
        print(result.stderr, file=sys.stderr)
        fail("registration form JavaScript syntax failed")
    print("PASS: registration form JavaScript syntax")
    print("Remote registration UI validation passed. This does not certify production readiness.")


if __name__ == "__main__":
    main()
