# n8n Multi-Agent Adoption Assessment

Date: 2026-12-11
Status: research only; no workflow imported or activated

## Scope and constraints

Assess `lucaswalter/n8n-ai-automations` as a source of reusable patterns for a free-only, multi-agent digital organization inside Jusoor AI.

Hard constraints:
- Work only on `feat/n8n-multi-agent-evaluation`.
- Do not merge to `main`, deploy, or alter production.
- Do not activate n8n workflows or external integrations during this assessment.
- Do not add paid services, API subscriptions, or paid hosting.
- Use synthetic data only.
- Keep CrewAI dispatch disabled unless separately authorized.
- Do not copy credentials, credential IDs, webhook IDs, or workflow instance IDs as usable Jusoor configuration.

## Source repository facts observed

- Public repository: https://github.com/lucaswalter/n8n-ai-automations
- The README describes a collection of n8n templates, agents, and automations.
- Relevant examples include a Marketing Team Agent, Web Developer Agent, WhatsApp Chatbot Agent, Gmail Agent, and AI News Data Ingestion.
- GitHub's repository content endpoint returned 404 for both `LICENSE` and `license`; no license grant was verified. Treat reuse/redistribution in a product as legally unapproved until the owner clarifies licensing.
- The repository security page indicates no SECURITY.md policy was detected.
- The checked workflow JSON exports are marked inactive (`active: false`); importing or enabling them would still be a separate operational action.

## Technical inspection

### 1. Marketing Team Agent
File: `marketing_team_agent.json`
- 17 nodes; includes a LangChain agent, Gemini model, memory window, Think tool, Perplexity research tool, webhook/chat triggers, and six Execute Workflow tool references.
- The linked subworkflow IDs refer to the author's n8n instance; these are not portable IDs for Jusoor. The referenced subworkflows must be independently reviewed and recreated/imported.
- README-described capabilities include newsletter drafting, image generation, content repurposing, research, email reports, and talking-avatar generation.
- Dependencies include Gemini and Perplexity credentials, with subworkflows described as using paid/external image/video/email services. Not suitable for a strict free-only rollout as-is.

### 2. Web Developer Agent
File: `web_developer_agent.json`
- 15 nodes; includes Airtop browser automation, Lovable integration, Gemini, agent tools, chat/webhook triggers, and two external workflow references.
- Depends on Airtop and Lovable; the README describes website scraping, PRD generation, and automated site building.
- Not suitable for the free-only baseline and should not be given repository write/deploy credentials.

### 3. WhatsApp Chatbot Agent
File: `whatsapp_ai_chatbot_agent.json`
- 19 nodes; includes WhatsApp trigger/send nodes, Gemini, Firecrawl, memory, chat/form triggers, and a hospitality-oriented prompt.
- It is a hotel/hospitality template, not a beneficiary-service workflow. Its knowledge base and policy prompts need complete replacement.
- Requires WhatsApp API credentials and Firecrawl/Gemini credentials. No WhatsApp messages should be sent during testing.

### 4. Gmail Agent
File: `ai_gmail_agent.json`
- 24 nodes; includes Gmail trigger/tools, Google Drive/Sheets/Docs, HTTP requests, Firecrawl, Gemini, and code nodes.
- The prompt and knowledge-base builder are tailored to a lawn-care business.
- Email reading/sending and external scraping create privacy and cost risks. If adapted later, begin in draft-only mode using synthetic data and least-privilege OAuth.

### 5. AI News Data Ingestion
File: `ai_news_data_ingestion.json`
- 80 nodes; uses multiple RSS feeds, Execute Workflow, LLM parsing, HTTP requests, Reddit, S3, and other integrations.
- This is the strongest reusable pattern for a non-sensitive research/monitoring agent, but it includes external providers and storage integrations that need replacement or explicit free-tier verification.
- Feed URLs, polling intervals, node versions, external endpoints, and workflow references need validation before any import.

## Recommendation for Jusoor

Use the source repository as a pattern library, not as a direct production dependency.

Recommended target architecture:
1. Jusoor AI Engine remains the policy and identity boundary.
2. CrewAI remains the agent planner/coordinator, with dispatch disabled until separately approved.
3. n8n, if later introduced, acts only as a constrained workflow adapter for deterministic integrations.
4. Supabase remains the source of truth for identities, permissions, workflow registry, approvals, audit events, and execution state.
5. Every workflow call must pass through an authenticated Jusoor adapter; no direct public webhook should expose privileged operations.
6. Human approval is required for outbound messages, record mutations, beneficiary decisions, external publication, or financial/administrative actions.

## Suggested multi-agent roles (design only)

- Operations Coordinator: decomposes work and routes requests; cannot directly mutate records.
- Intake & Classification Agent: classifies synthetic requests and proposes routing.
- Research & Monitoring Agent: collects public information and returns cited summaries.
- Documentation Agent: drafts reports, SOPs, and internal knowledge articles.
- Communications Drafting Agent: prepares WhatsApp/email drafts only; no send permission.
- QA & Compliance Agent: checks provenance, missing facts, privacy, policy, and approval requirements.
- Workflow Operator: executes allow-listed, idempotent n8n workflows only after authorization.

## Free-only implementation path

Phase 0 (this branch): document inventory and architecture assessment only.
Phase 1: create a small, native Jusoor workflow registry and mock adapter; no n8n server or external API required.
Phase 2: prototype one deterministic workflow locally or in an already available free environment, with synthetic fixtures and no outbound side effects.
Phase 3: evaluate whether self-hosted n8n Community Edition fits the available free compute limits. Do not assume always-on hosting is free; do not provision a new service without approval.
Phase 4: connect Supabase only through the existing authenticated server-side boundary after schema, RLS, and service-role handling are reviewed.

## Acceptance gates before any runtime use

- License/reuse rights clarified.
- No paid API or usage-metered dependency in the selected workflow.
- No embedded secrets, author-specific workflow IDs, or unreviewed webhooks.
- Node packages and community nodes inventoried and pinned.
- Workflow JSON schema validated against the chosen n8n version.
- Prompt injection, SSRF, data exfiltration, and unsafe tool execution reviewed.
- Authentication, authorization, rate limits, idempotency, retries, and audit logging implemented.
- Synthetic-data tests pass; outbound side effects disabled by default.
- Explicit approval before enabling any workflow or connecting real beneficiary data.

## Current outcome

Assessment documentation only. No n8n workflows were imported, no service was created, no credentials were added, no workflow was activated, no Supabase schema was changed, and no production branch or deployment was touched.
