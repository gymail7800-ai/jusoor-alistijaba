#!/usr/bin/env python3
"""Repeatable safety acceptance checks for the isolated V3 preview.

These checks validate repository-level preview guarantees. They do not prove
server authorization, real authentication, RLS, or production readiness.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "index.html").read_text(encoding="utf-8")
WORKER = (ROOT / "sw.js").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")


class PreviewIsolationTests(unittest.TestCase):
    def test_supabase_is_deliberately_disabled(self):
        self.assertRegex(HTML, r"const\s+sb\s*=\s*null\s*;")
        self.assertNotIn("supabase-js@", HTML)
        self.assertNotIn("qqblgfwujlvvngknaqow.supabase.co", HTML)
        self.assertNotIn("sb_publishable_", HTML)

    def test_preview_storage_is_separate_from_v2(self):
        self.assertIn("jusoor_response_v3_preview", HTML)
        self.assertNotIn("jusoor_response_v2", HTML)
        self.assertNotIn("jusoor_v2_donor", HTML)
        self.assertNotIn("jusoor_v2_agent", HTML)

    def test_preview_discloses_synthetic_data_and_demo_auth(self):
        self.assertIn("نسخة تطوير ومعاينة معزولة", HTML)
        self.assertIn("جميع السجلات المعروضة أمثلة اصطناعية", HTML)
        self.assertIn("تسجيل الدخول والصلاحيات تجريبية", HTML)
        self.assertIn("حسابات الاختبار وكلمات المرور ليست نظام هوية حقيقياً", README)

    def test_seeded_entities_are_explicitly_demo_entities(self):
        for label in ("مورد تجريبي", "مندوب تجريبي", "جهة مانحة تجريبية"):
            with self.subTest(label=label):
                self.assertIn(label, HTML)
        self.assertGreaterEqual(HTML.count("gps:null"), 6)

    def test_seed_data_does_not_contain_known_legacy_coordinates(self):
        known_coordinates = (
            "15.4298", "13.0471", "13.2215", "13.8093",
            "12.8897", "14.5235", "12.8901", "14.5231",
        )
        for coordinate in known_coordinates:
            with self.subTest(coordinate=coordinate):
                self.assertNotIn(coordinate, HTML)

    def test_offline_worker_is_scoped_to_same_origin_app_shell(self):
        self.assertIn("request.method !== 'GET'", WORKER)
        self.assertIn("url.origin !== self.location.origin", WORKER)
        self.assertIn("isAppShellPath(url.pathname)", WORKER)
        self.assertIn("'./index.html', './manifest.json', './icon.svg'", WORKER)
        self.assertNotIn("caches.match(request.url)", WORKER)

    def test_preview_docs_disclaim_cloud_sync(self):
        self.assertIn("لا توجد مزامنة سحابية", HTML)
        self.assertIn("لا توجد مزامنة سحابية", README)
        self.assertIn("لا توجد", README)

    def test_public_preview_has_read_only_notice(self):
        self.assertIn("وضع العرض للزوار (قراءة فقط)", HTML)
        self.assertIn("للتعديل أو التمويل أو إضافة فجوة يرجى تسجيل الدخول", HTML)


if __name__ == "__main__":
    unittest.main(verbosity=2)
