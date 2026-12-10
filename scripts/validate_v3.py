#!/usr/bin/env python3
"""Static safety and syntax checks for the isolated V3 preview."""
from html.parser import HTMLParser
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HTML_FILE = ROOT / "index.html"
SERVICE_WORKER = ROOT / "sw.js"
source = HTML_FILE.read_text(encoding="utf-8")

class StructureCheck(HTMLParser):
    def __init__(self):
        super().__init__()
        self.html_count = 0
        self.head_count = 0
        self.body_count = 0
    def handle_starttag(self, tag, attrs):
        self.html_count += tag == "html"
        self.head_count += tag == "head"
        self.body_count += tag == "body"

parser = StructureCheck()
parser.feed(source)
assert parser.html_count == 1, "Expected one html root"
assert parser.head_count == 1, "Expected one head"
assert parser.body_count == 1, "Expected one body"

assert "<title>جسور الاستجابة V3 | بيئة التطوير والمعاينة</title>" in source
assert "نسخة تطوير ومعاينة معزولة" in source
assert "jusoor_response_v3_preview" in source
assert "jusoor_v3_preview_tab" in source
assert "const sb = null;" in source, "V3 preview must not connect to Supabase"
assert "supabase-js@" not in source, "Supabase client must not be loaded in preview"
assert "qqblgfwujlvvngknaqow.supabase.co" not in source
assert "sb_publishable_" not in source
assert "jusoor_response_v2" not in source, "V3 must not reuse V2 local storage"
assert "جميع السجلات المعروضة أمثلة اصطناعية" in source, "Preview must label all displayed seed records as synthetic"
assert "مورد تجريبي" in source and "مندوب تجريبي" in source and "جهة مانحة تجريبية" in source
for coordinate in ("15.4298", "13.0471", "13.2215", "13.8093", "12.8897", "14.5235", "12.8901", "14.5231"):
    assert coordinate not in source, f"Realistic seeded GPS coordinate remains: {coordinate}"
for legacy_key in ("jusoor_v2_donor", "jusoor_v2_agent"):
    assert legacy_key not in source, f"V3 must not reuse legacy V2 key: {legacy_key}"

script_blocks = re.findall(r"<script([^>]*)>(.*?)</script>", source, re.IGNORECASE | re.DOTALL)
inline_scripts = [body for attrs, body in script_blocks if not re.search(r"\bsrc\s*=", attrs, re.IGNORECASE)]
assert inline_scripts, "Expected at least one inline script"
for index, script in enumerate(inline_scripts, start=1):
    with tempfile.NamedTemporaryFile("w", suffix=f"-inline-{index}.js", encoding="utf-8") as js_file:
        js_file.write(script)
        js_file.flush()
        subprocess.run(["node", "--check", js_file.name], check=True)

assert SERVICE_WORKER.is_file(), "V3 service worker is missing"
subprocess.run(["node", "--check", str(SERVICE_WORKER)], check=True)

print(f"V3 static checks passed ({len(inline_scripts)} inline script block(s) and service worker).")
