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
HUMANITARIAN_HTML = ROOT / "humanitarian-demo.html"
README = ROOT / "README.md"
BROWSER_TEST = ROOT / "scripts" / "test_preview_browser.cjs"


def fail(message: str) -> None:
    print(f"FAIL: {message}")
    raise SystemExit(1)


def main() -> None:
    if not HTML.is_file():
        fail("index.html is missing")
    source = HTML.read_text(encoding="utf-8")
    if not HUMANITARIAN_HTML.is_file():
        fail("humanitarian-demo.html is missing")
    humanitarian_source = HUMANITARIAN_HTML.read_text(encoding="utf-8")
    readme = README.read_text(encoding="utf-8") if README.is_file() else ""
    browser_test = BROWSER_TEST.read_text(encoding="utf-8") if BROWSER_TEST.is_file() else ""

    required = {
        "humanitarian dashboard is linked from V3 preview": ("./humanitarian-demo.html", source),
        "humanitarian dashboard is Arabic RTL": ('<html lang="ar" dir="rtl">', humanitarian_source),
        "humanitarian dashboard declares synthetic-only mode": ("بيانات اصطناعية فقط", humanitarian_source),
        "humanitarian dashboard includes case, needs, referral, assistance and workflow panels": ("panel-assistance", humanitarian_source),
        "humanitarian dashboard includes in-memory workflow simulation": ("advanceStage", humanitarian_source),
        "Arabic RTL document": ('<html lang="ar" dir="rtl">', source),
        "Android touch targets are at least 44px": ("min-height:44px", source),
        "critical CDN and font origins use preconnect hints": ("href=\"https://fonts.gstatic.com\" crossorigin", source),
"V3 preview declares an installable web manifest": ('<link rel="manifest" href="./manifest.json">', source),
        "V3 preview registers only its same-scope service worker": ("navigator.serviceWorker.register('./sw.js'", source),
        "offline worker uses a versioned V3-only cache namespace": ("jusoor-v3-preview-shell-v1", (ROOT / "sw.js").read_text(encoding="utf-8")),
        "offline worker ignores cross-origin requests": ("url.origin !== self.location.origin", (ROOT / "sw.js").read_text(encoding="utf-8")),
        "offline worker ignores all non-shell same-origin paths": ("!isAppShellPath(url.pathname)", (ROOT / "sw.js").read_text(encoding="utf-8")),
        "offline worker preserves unrelated caches": ("key.startsWith(CACHE_PREFIX)", (ROOT / "sw.js").read_text(encoding="utf-8")),
        "browser tests verify offline shell reload": ("isolated app shell is cached", browser_test),
        "browser tests assert shell cache contains no non-shell assets": ("cache contains a non-shell resource", browser_test),
        "browser tests detect elements outside mobile viewport": ("element extends beyond mobile viewport", browser_test),
        "local preview discloses no cloud sync": ("لا توجد مزامنة سحابية في هذه المعاينة", source),
        "network status is explicitly device-reported, not server reachability": ("لا تثبت الوصول إلى الإنترنت أو الخادم", source),
        "online and offline transitions refresh the preview badge": ("window.addEventListener('online'", source),
        "V3 preview page title": ("V3 Preview", source),
        "visible preview warning": ("نسخة تطوير ومعاينة معزولة", source),
        "production database disabled": ("const sb = null;", source),
        "preview-specific local storage": ("jusoor_response_v3_preview", source),
        "README marks prototype status": ("V3 Preview / Prototype", readme),
        "README discloses offline shell and absence of a sync queue": ("لا توجد مزامنة سحابية أو قائمة إرسال معلّقة", readme),
        "Playwright browser test file exists": ("require('playwright')", browser_test),
        "browser tests cover guest/donor/rep/admin roles": ("admin UI role controls", browser_test),
        "browser tests exercise synthetic hostile stored text": ("synthetic hostile stored text remains inert", browser_test),
        "browser tests document localStorage auth bypass": ("localStorage role tampering demonstrates", browser_test),
        "GPS error message is HTML-escaped": ("${esc(msg)}", source),
        "duplicate warning values are HTML-escaped": ("${esc(dup.g.ref)}", source),
        "certificate SVG reference is HTML-escaped": (">${esc(g.ref)}</text>", source),
        "stored preview IDs are validated": ("if(validPreviewState(s)) return s;", source),
        "donor and field references are HTML-escaped": ("${esc(g.ref)}", source),
        "certificate number is HTML-escaped": ("${esc(certNumber(g))}", source),
        "certificate table reference is HTML-escaped": ("'+esc(g.ref)+'", source),
        "dynamic family counts are HTML-escaped": ("${esc(g.families)}", source),
        "offer duration is HTML-escaped": ("${esc(o.isEst?'غير محددة':durText(o.duration,o.unit))}", source),
        "public guest redaction helper exists": ("function redactPublicViews()", source),
        "public guests cannot open detailed certificates": ("if(!currentUser){ toast('شهادة التوثيق التفصيلية للمستخدمين المخولين فقط','warn'); return; }", source),
        "browser tests assert guest adoption controls are absent": ('button[onclick^=', browser_test),
        "browser tests assert guest offer forms are absent": ("#view-donor details", browser_test),
        "browser tests assert guest certificate controls are absent": ('openCert(', browser_test),
        "browser tests cover 360/390/412px mobile widths and 44px controls": ("mobile viewport widths remain usable", browser_test),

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
        if re.search(pattern, source + humanitarian_source, re.IGNORECASE):
            fail(f"possible production endpoint or privileged secret found: {pattern}")
    print("PASS: no production Supabase endpoint or privileged secret in preview HTML")

    forbidden_code = {
        "dynamic eval": r"\beval\s*\(",
        "dynamic Function constructor": r"\bnew\s+Function\s*\(",
        "document.write": r"\bdocument\.write\s*\(",
    }
    for label, pattern in forbidden_code.items():
        if re.search(pattern, source + humanitarian_source, re.IGNORECASE):
            fail(f"forbidden executable HTML pattern found: {label}")
    print("PASS: no eval, Function constructor, or document.write")

    if "<form" in humanitarian_source or 'type="file"' in humanitarian_source or 'type="tel"' in humanitarian_source:
        fail("humanitarian dashboard must not collect or submit user data")
    if "fetch(" in humanitarian_source or "XMLHttpRequest" in humanitarian_source or "WebSocket" in humanitarian_source:
        fail("humanitarian dashboard must not make network calls")
    if "localStorage" in humanitarian_source or "sessionStorage" in humanitarian_source or "indexedDB" in humanitarian_source:
        fail("humanitarian dashboard must not persist browser data")
    print("PASS: humanitarian dashboard has no intake form, network calls, or browser persistence")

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

    id_line = next((line for line in source.splitlines() if line.startswith("function validPreviewId(")), None)
    gps_line = next((line for line in source.splitlines() if line.startswith("function validPreviewGps(")), None)
    state_line = next((line for line in source.splitlines() if line.startswith("function validPreviewState(")), None)
    if not id_line or not gps_line or not state_line or "if(validPreviewState(s)) return s;" not in source:
        fail("stored preview identifier validation is missing or not used by load()")

    id_test = (
        id_line + "\n" + gps_line + "\n" + state_line + "\n"
        + "const valid = {gaps:[{id:'mju7abcde123',offers:[{id:'mju7abcde456'}],status:'verified'}]};\n"
        + "const validAccount = {id:'acc-admin'};\n"
        + "const hostileAccount = {id:\"x' onclick='alert(1)\"};\n"
        + "if (!validPreviewId('mju7abcde123') || validPreviewId('bad id') || validPreviewId('<img>') || validPreviewId(\"x'\") || !validPreviewState(valid) || validPreviewState({...valid,gaps:[{...valid.gaps[0],id:\"x'\"}]}) || !validPreviewState({...valid,accounts:[validAccount]}) || validPreviewState({...valid,accounts:[hostileAccount]})) process.exit(1);\n"
    )
    id_result = subprocess.run(["node", "-e", id_test], text=True, capture_output=True, check=False)
    if id_result.returncode:
        print(id_result.stderr, file=sys.stderr)
        fail("stored identifier validation failed synthetic tampering tests")
    print("PASS: stored gap/offer IDs, statuses, and account IDs reject synthetic tampering")

    role_names = ("isAdmin", "isDonor", "isRep", "canEdit")
    role_functions = []
    for name in role_names:
        match = re.search(r"function " + name + r"\(\)\{[^}]*\}", source)
        if not match:
            fail(f"preview UI role helper is missing: {name}")
        role_functions.append(match.group(0))
    role_test = "let currentUser = null;\n" + "\n".join(role_functions) + "\n"
    role_test += (
        "const cases = ["
        + "{role:null,admin:false,donor:false,rep:false,edit:false},"
        + "{role:'donor',admin:false,donor:true,rep:false,edit:true},"
        + "{role:'rep',admin:false,donor:false,rep:true,edit:true},"
        + "{role:'admin',admin:true,donor:true,rep:true,edit:true}"
        + "];\n"
        + "for (const c of cases) { currentUser = c.role ? {role:c.role} : null; "
        + "if (isAdmin()!==c.admin || isDonor()!==c.donor || isRep()!==c.rep || canEdit()!==c.edit) process.exit(1); }\n"
    )
    role_result = subprocess.run(["node", "-e", role_test], text=True, capture_output=True, check=False)
    if role_result.returncode:
        print(role_result.stderr, file=sys.stderr)
        fail("preview UI role helper smoke test failed")
    print("PASS: synthetic guest/donor/rep/admin UI role helper smoke test (not backend authorization)")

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
    humanitarian_scripts = re.findall(
        r"<script(?![^>]*\bsrc\s*=)[^>]*>(.*?)</script\s*>",
        humanitarian_source,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not scripts or not humanitarian_scripts:
        fail("inline JavaScript block missing from V3 or humanitarian preview")
    for index, code in enumerate(scripts + humanitarian_scripts, start=1):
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
    print(f"PASS: JavaScript syntax ({len(scripts)} V3 + {len(humanitarian_scripts)} humanitarian inline block(s))")
    print("V3 preview validation passed. This does not certify production readiness.")


if __name__ == "__main__":
    main()
