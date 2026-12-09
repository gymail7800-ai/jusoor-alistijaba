# Jusoor Copilot & GitHub Agents Instructions

Follow all architecture, Arabic RTL mobile-first UX, and security rules in `AGENTS.md` at the repository root.

- Keep `index.html` valid HTML5 and pass `node --check` for all inline `<script>` tags.
- Use `textContent` instead of `innerHTML` for user inputs.
- Never hardcode secrets, tokens, or personal beneficiary data, and never modify `.github/workflows/` unless explicitly asked.
