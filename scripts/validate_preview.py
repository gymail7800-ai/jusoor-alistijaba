#!/usr/bin/env python3
"""Read-only safety checks for the isolated Jusoor V3 preview."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "index.html"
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
        "README marks prototype status": ("V3 Preview / Prototype", readme),
        "GPS error message is HTML-escaped": ("${esc(msg)}", source),
        "duplicate warning values are HTML-escaped": ("${esc(dup.g.ref)}", source),
        "certificate SVG reference is HTML-escaped": (">${esc(g.ref)}</text>", source),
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

    forbidden_code = {
        "dynamic eval": r"\beval\s*\(",
        "dynamic Function constructor": r"\bnew\s+Function\s*\(",
        "document.write": r"\bdocument\.write\s*\(",
    }
    for label, pattern in forbidden_code.items():
        if re.search(pattern, source, re.IGNORECASE):
            fail(f"forbidden executable HTML pattern found: {label}")
    print("PASS: no eval, Function constructor, or document.write")

    esc_match = re.search(r"function\s+esc\s*\(s\)\s*\{.*?\n\}", source, re.DOTALL)
    if not esc_match:
        fail("HTML escaping helper esc(s) is missing")

    escape_cases = [
        ["<script>alert(1)</script>", "&lt;script&gt;alert(1)&lt;/script&gt;"],
        ["\"'&<>", "&quot;&#39;&amp;&lt;&gt;"],
        [None, ""],
    ]
    node_test = (
        esc_match.group(0)
        + "\nconst cases = " + json.dumps(escape_cases, ensure_ascii=False) + ";\n"
        + "for (const [input, expected] of cases) {\n"
        + "  const actual = esc(input);\n"
        + "  if (actual !== expected) { console.error({input, expected, actual}); process.exit(1); }\n"
        + "}\n"
    )
    escape_result = subprocess.run(
        ["node", "-e", node_test], text=True, capture_output=True, check=False
    )
    if escape_result.returncode:
        print(escape_result.stderr, file=sys.stderr)
        fail("HTML escaping helper failed synthetic hostile-input tests")
    print("PASS: HTML escaping helper on synthetic hostile inputs")

    html_sinks = list(re.finditer(r"\.innerHTML\s*=", source))
    sink_lines = sorted({source.count("\n", 0, match.start()) + 1 for match in html_sinks})
    print(
        f"REVIEW: {len(html_sinks)} innerHTML assignment(s) remain; "
        "manual context-by-context review is still required"
    )
    if sink_lines:
        print("REVIEW: innerHTML source lines: " + ", ".join(map(str, sink_lines)))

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
