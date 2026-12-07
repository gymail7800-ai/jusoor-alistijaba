#!/usr/bin/env python3
"""Read-only baseline checks for the Jusoor rebuild branch."""
from __future__ import annotations

import ast
import re
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ERRORS: list[str] = []
CHECKS = 0


def check(condition: bool, message: str) -> None:
    global CHECKS
    CHECKS += 1
    if condition:
        print(f"PASS: {message}")
    else:
        ERRORS.append(message)
        print(f"FAIL: {message}")


class InlineScripts(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.current_type: str | None = None
        self.current_src = False
        self.parts: list[str] = []
        self.scripts: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag.lower() != "script":
            return
        values = dict(attrs)
        self.current_type = (values.get("type") or "").lower()
        self.current_src = "src" in values
        self.parts = []

    def handle_data(self, data: str) -> None:
        if self.current_type is not None and not self.current_src:
            self.parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() != "script" or self.current_type is None:
            return
        if self.current_type in ("", "text/javascript", "application/javascript", "module"):
            source = "".join(self.parts).strip()
            if source:
                self.scripts.append((self.current_type or "classic", source))
        self.current_type = None
        self.current_src = False
        self.parts = []


def main() -> int:
    index = ROOT / "index.html"
    check(index.is_file() and index.stat().st_size > 0, "index.html exists and is non-empty")
    if not index.exists():
        return 1

    html = index.read_text(encoding="utf-8")
    check(bool(re.search(r"<!doctype\s+html", html, re.I)), "HTML5 doctype exists")
    check(bool(re.search(r'<html\b[^>]*\bdir=["\']rtl["\']', html, re.I)), "document declares RTL direction")

    parser = InlineScripts()
    parser.feed(html)
    check(bool(parser.scripts), "inline application JavaScript was discovered")

    node = subprocess.run(["node", "--version"], capture_output=True, text=True)
    check(node.returncode == 0, "Node.js is available for JavaScript syntax checks")
    if node.returncode == 0:
        for number, (_, source) in enumerate(parser.scripts, start=1):
            with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8") as handle:
                handle.write(source)
                handle.flush()
                result = subprocess.run(["node", "--check", handle.name], capture_output=True, text=True)
            check(result.returncode == 0, f"inline JavaScript block {number} parses")
            if result.returncode:
                print((result.stderr or result.stdout)[-2500:])

    bot = ROOT / "bot" / "bot.mjs"
    check(bot.is_file(), "Telegram bot source exists")
    if bot.is_file():
        result = subprocess.run(["node", "--check", str(bot)], capture_output=True, text=True)
        check(result.returncode == 0, "Telegram bot JavaScript parses")
        if result.returncode:
            print((result.stderr or result.stdout)[-2500:])

    py_files = sorted((ROOT / "crewai").glob("*.py"))
    check(bool(py_files), "CrewAI Python agents exist")
    for path in py_files:
        try:
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            check(True, f"Python syntax parses: {path.relative_to(ROOT)}")
        except SyntaxError as exc:
            check(False, f"Python syntax parses: {path.relative_to(ROOT)}:{exc.lineno}")
            print(exc)

    # Reject only unmistakably private credential material; public publishable keys are allowed.
    scan_paths = [index, ROOT / "README.md", *py_files, bot]
    private_patterns = (
        re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----"),
        re.compile(r"\bservice_role\b", re.I),
        re.compile(r"\bsk-[A-Za-z0-9]{24,}\b"),
    )
    for path in scan_paths:
        if not path.is_file():
            continue
        content = path.read_text(encoding="utf-8", errors="replace")
        found = any(pattern.search(content) for pattern in private_patterns)
        check(not found, f"no obvious private credential marker in {path.relative_to(ROOT)}")

    print(f"\nChecks: {CHECKS - len(ERRORS)} passed, {len(ERRORS)} failed.")
    return 1 if ERRORS else 0


if __name__ == "__main__":
    sys.exit(main())
