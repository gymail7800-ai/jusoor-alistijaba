#!/usr/bin/env python3
"""Static safety checks for the remote registration browser-only preview."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
page = (ROOT / "remote-registration-preview.html").read_text(encoding="utf-8")
dashboard = (ROOT / "humanitarian-demo.html").read_text(encoding="utf-8")
checks = {
    "Arabic RTL mobile page": '<html lang="ar" dir="rtl">' in page and 'name="viewport"' in page,
    "explicit synthetic-only warning": "لا تدخل اسمك الحقيقي" in page and "بيانات وهمية فقط" in page,
    "no real-data retention promise": "تختفي عند تحديث الصفحة" in page,
    "registration form is present": '<form id="intakeForm"' in page,
    "consent acknowledgement is required": 'id="demoConsent" type="checkbox" required' in page,
    "no document upload control": 'type="file"' not in page,
    "no network submission or fetch": not re.search(r'\b(fetch|XMLHttpRequest|WebSocket|sendBeacon)\b', page),
    "no browser persistence": not re.search(r'\b(localStorage|sessionStorage|indexedDB|caches)\b', page),
    "no precise geolocation": "geolocation" not in page,
    "no external script or stylesheet": not re.search(r'<(?:script|link)[^>]+https?://', page, re.I),
    "demo reference is clearly non-operational": "DEMO-REG-" in page and "ليس طلبًا مرسلًا" in page,
    "dashboard links to registration preview": './remote-registration-preview.html' in dashboard,
}
failed = [name for name, ok in checks.items() if not ok]
for name, ok in checks.items():
    print(("PASS: " if ok else "FAIL: ") + name)
if failed:
    raise SystemExit(1)
