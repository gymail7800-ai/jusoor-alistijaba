# AGENTS.md — Jusoor AI Platform Guidelines

## Project Overview
**Jusoor Alistijaba** (`jusoor-alistijaba`) is a free, mobile-first Arabic humanitarian & displaced-persons registration platform hosted on GitHub Pages (`index.html`) and backed by Supabase (`jusoor-ai-chat`), CrewAI (`crewai/`), and Telegram notifications.

## Core Architecture & File Boundaries
- **`index.html` (`main`)**: Single-page RTL Arabic web app (Tailwind CSS, Dexie.js offline queue, Fuse.js, Leaflet, Chart.js, SheetJS, QRCode).
- **`crewai/`**: Cloud AI agents (`jusoor_crew.py`, `dev_crew.py`, `issue_dev_crew.py`) using `gemini/gemini-3.5-flash-lite`.
- **`docs/`**: Audit logs (`AI_AUDIT_LOG.md`) and agent reports.
- **Strictly Protected**: Never modify `.github/workflows/*`, `.env`, or expose `GEMINI_API_KEY`, `TELEGRAM_BOT_TOKEN`, `SUPABASE_SERVICE_ROLE_KEY`, or displaced-persons PII (`beneficiary_pii`).

## Coding & UX Rules for AI Agents
1. **Arabic RTL & Mobile-First**: All user-facing UI text must be clear Arabic (`dir="rtl"`), responsive for Android phones, and free of paid-service or desktop-only assumptions.
2. **XSS-Safe DOM**: Prefer `document.createElement` + `textContent` over `innerHTML` for any user-provided data. Never use `eval()`, `document.write()`, `new Function()`, or unapproved external `<script src=...>`.
3. **Validation**: Every change to `index.html` must pass `node --check` on all inline `<script>` blocks.
4. **Human-in-the-Loop**: Never auto-merge to `main`; always open a Pull Request for review.
