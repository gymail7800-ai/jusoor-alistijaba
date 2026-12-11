#!/usr/bin/env python3
"""Static safety checks for the remote registration browser-only preview."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
page = (ROOT / "remote-registration-preview.html").read_text(encoding="utf-8")
dashboard = (ROOT / "humanitarian-demo.html").read_text(encoding="utf-8")
tracking = (ROOT / "remote-registration-tracking-preview.html").read_text(encoding="utf-8")
staff = (ROOT / "remote-registration-staff-preview.html").read_text(encoding="utf-8")
checks = {
    "Arabic RTL mobile page": '<html lang="ar" dir="rtl">' in page and 'name="viewport"' in page,
    "explicit synthetic-only warning": "لا تدخل اسمك الحقيقي" in page and "بيانات وهمية فقط" in page,
    "no real-data retention promise": "تختفي عند تحديث الصفحة" in page,
    "registration form is present": '<form id="intakeForm"' in page,
    "consent acknowledgement is required": 'id="demoConsent" type="checkbox" required' in page,
    "no document upload control": 'type="file"' not in page,
    "no network submission or fetch": not re.search(r'\\b(fetch|XMLHttpRequest|WebSocket|sendBeacon)\\b', page),
    "no browser persistence": not re.search(r'\\b(localStorage|sessionStorage|indexedDB|caches)\\b', page),
    "no precise geolocation": "geolocation" not in page,
    "no external script or stylesheet": not re.search(r'<(?:script|link)[^>]+https?://', page, re.I),
    "demo reference is clearly non-operational": "DEMO-REG-" in page and "ليس طلبًا مرسلًا" in page,
    "dashboard links to registration preview": './remote-registration-preview.html' in dashboard,
    "tracking page is Arabic RTL and mobile-ready": '<html lang="ar" dir="rtl">' in tracking and 'name="viewport"' in tracking,
    "tracking accepts only fixed synthetic references": "DEMO-REG-0001" in tracking and "DEMO-REG-0002" in tracking,
    "tracking page has no network or persistence": all(token not in tracking for token in ("fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon", "localStorage", "sessionStorage", "indexedDB")),
    "tracking page has explicit demo warning": "لا توجد طلبات حقيقية" in tracking and "لا تعكس طلبًا حقيقيًا" in tracking,
    "registration links to tracking preview": "./remote-registration-tracking-preview.html" in page,
    "staff preview is Arabic RTL and mobile-ready": '<html lang="ar" dir="rtl">' in staff and 'name="viewport"' in staff,
    "staff preview uses only synthetic records": "SYN-REG-101" in staff and "SYN-REG-102" in staff and "أسرة تجريبية" in staff,
    "staff preview has no network or persistence": all(token not in staff for token in ("fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon", "localStorage", "sessionStorage", "indexedDB")),
    "staff preview labels actions as simulation": "محاكاة فقط" in staff and "بيانات اصطناعية فقط" in staff,
    "role selector and least-privilege simulation exist": all(token in staff for token in ('id="roleSelect"', 'intake_worker', 'reviewer', 'supervisor', 'auditor', 'role.review', 'role.need')),
    "staff preview explicitly denies real authorization": "ليست تسجيل دخول أو نظام صلاحيات حقيقيًا" in staff,
    "dashboard links to staff preview": './remote-registration-staff-preview.html' in dashboard,
}
failed = [name for name, ok in checks.items() if not ok]
for name, ok in checks.items():
    print(("PASS: " if ok else "FAIL: ") + name)
if failed:
    raise SystemExit(1)
