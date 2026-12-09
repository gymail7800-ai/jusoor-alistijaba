---
name: jusoor-ui-feature
description: Safe pattern for adding mobile-first Arabic RTL features to Jusoor index.html without breaking inline JS or exposing PII.
---

# Jusoor UI Feature Skill

1. Place new `<section>` blocks inside `<main>` in `index.html` with `dir="rtl"` and Tailwind responsive classes (`grid-cols-1 md:grid-cols-3`).
2. Wrap all initialization logic in a self-contained IIFE right before the final `</script>` tag.
3. Build DOM elements with `document.createElement` and `textContent` (never inject untrusted strings with `innerHTML`).
4. Verify all inline `<script>` tags pass `node --check` before opening a Pull Request.
