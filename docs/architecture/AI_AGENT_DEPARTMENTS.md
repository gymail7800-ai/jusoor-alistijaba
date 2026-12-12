# Jusoor AI — six-department agent operating model

**Status:** role contracts and sequential CrewAI adapter are implemented for development tests. Live CrewAI execution remains disabled unless separately configured and approved.

| Department | Agent role | Internal responsibility |
|---|---|---|
| Executive coordination | `executive` | Coordinate the six departments, prioritize internal tasks, monitor service health, and explain decisions. |
| User experience and development | `ux` | Arabic RTL mobile registration, accessibility, and product improvements. |
| Data and transparency | `data` | Data quality, duplicate signals, receipt evidence, and audit integrity. |
| Partnerships and sustainability | `partnerships` | Donor/supplier/association models and financial sustainability analysis. |
| Needs and rapid response | `response` | Declared-needs classification and seven-day gap analysis for shelter, water, connectivity, and energy. |
| Training and quality | `quality` | Training material, quality standards, fairness checks, and improvement proposals. |

## Agent boundaries

- Multi-agent orchestration runs sequentially and passes only the previous stage's output to the next stage.
- Agents receive no tools, database credentials, browser, Telegram, social publishing, or write capabilities.
- Inputs are untrusted. The live adapter requires a trusted server-side classification of `synthetic` or `deidentified`.
- Agents return analysis and recommendations only. They do not decide final eligibility, reject applicants, label fraud, sign agreements, move funds, or send messages.
- Financial actions, external communications, and other consequential operations remain behind separate authorization and approval controls.
- Legacy single-role names `operations`, `oversight`, and `reporting` remain accepted for compatibility; they are not additional departments.

## Activation state

- Mock mode is the safe default.
- The optional CrewAI dependency is not required for the normal test suite.
- No model provider key, paid service, external channel, or background dispatch is enabled by this change.
