#!/usr/bin/env python3
"""Static safety and syntax checks for the isolated V3 preview."""
from html.parser import HTMLParser
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PREVIEW_FILE = ROOT / "previews" / "v3-preview.html"
HTML_FILE = PREVIEW_FILE if PREVIEW_FILE.exists() else ROOT / "index.html"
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

script_blocks = re.findall(r"<script([^>]*)>([\s\S]*?)</script>", source, re.IGNORECASE)
inline_scripts = [body for attrs, body in script_blocks if not re.search(r"\bsrc\s*=", attrs, re.IGNORECASE)]
assert len(inline_scripts) == 1, f"Expected one inline script, found {len(inline_scripts)}"
with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8") as js_file:
    js_file.write(inline_scripts[0])
    js_file.flush()
    subprocess.run(["node", "--check", js_file.name], check=True)

print("V3 static checks passed.")
