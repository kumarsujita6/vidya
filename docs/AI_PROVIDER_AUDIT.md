## 0.4.3 verification update

The [current SIWC implementation and sources](V043_CHATGPT_INTEGRATION.md) supersede the earlier proposal below. Direct ChatGPT discovery uses the authorized catalogue, never a CLI model guess. The supported academic choice is the exact listed Astra slug. No CLI harness is launched by this provider. Both historical CLI smoke measurements remain intact. Live SIWC sign-in, plan eligibility, response capabilities and performance have yet to be measured. No API key, billing or Gemini integration was introduced.

# VIDYA Studio v0.4.1 — AI Provider Capability & Automation Audit

**Date:** 2027-01-01  
**Branch:** `feature/vidya-automation-v0.4.1` (base `a2c8bad`, Studio `0.4.0`, Android `0.2.0`)  
**Scope:** Investigation and architecture audit only. No Android/Studio runtime code modified, no live generation calls made, no credentials accessed, no billing enabled, no textbook material transmitted.

## Status legend

- **VERIFIED** — Directly confirmed via official documentation, official MCP doc retrieval, or read-only inspection of installed binaries and SQLite workspace metadata.
- **CONDITIONAL** — Technically documented or supported, but depends on account-specific entitlement, consent, or post-login discovery that cannot be confirmed without owner action.
- **UNAVAILABLE** — Confirmed absent, unsupported, or blocked in the inspected environment or official pricing/plan rules.
- **UNVERIFIED** — Not directly tested or not explicitly stated in retrieved official documentation.

## Owner model policy

| Role | Authorised models | Restriction |
|---|---|---|
| Software engineering, testing, technical audits | Gemini Helium (Antigravity) | Permitted for code & audits only. |
| Academic teaching content generation | **Gemini 4 Neon**, **GPT-6.3 Astra** (`low` or equivalent supported reasoning effort) | **Helium must NEVER be substituted silently** for Neon or Astra in academic generation. |

---

## 1. Executive Summary Matrix

| Capability / Path | Status | Key Finding |
|---|---|---|
| OpenAI Sign in with ChatGPT (SIWC) for open-source local apps | **VERIFIED** | Explicitly targeted at open-source & local tools using OAuth 2.0 + PKCE + loopback redirect and dynamic client registration (`dynamic_agent_client`). |
| OpenAI Responses API (`/v1/responses`) via ChatGPT plan | **VERIFIED** | Uses Bearer OAuth token with `chatgpt.tokens.use.direct` scope, `stream: true`, `store: false`, no separate API key required when entitled. |
| `gpt-6.3-astra` specs (1.05M ctx, images, JSON Schema, `reasoning_effort`) | **VERIFIED** | Supports text/image/audio/video, strict structured outputs, and `low`/`medium`/`high`/`xhigh`/`max` effort. |
| `gpt-6.3-astra` (`low`) specifically on owner's ChatGPT Plus SIWC grant | **CONDITIONAL** | Must be checked dynamically via `GET /v1/models` (`visibility == "list"`) after owner-initiated SIWC login. |
| Automated background/bulk generation under ChatGPT Plus SIWC | **CONDITIONAL** | Plan limits are capped (not unlimited); tokens must remain local; no silent fallback to API keys; session-bounded user-triggered queues recommended. |
| Codex CLI `0.180.0` installed & authenticated with ChatGPT | **VERIFIED** | Installed locally; `generation.py` pins exact version string `codex-cli 0.180.0` and lacks `--model` / `--effort`. |
| Gemini 4 Neon (`gemini-4-neon`) API specs (1M ctx, images, JSON Schema, thinking) | **VERIFIED** | Supports text/image input, constrained JSON Schema / Pydantic decoding, thinking levels (`low`–`xhigh`), and Batch API (50% discount). |
| Gemini 4 Neon on Gemini Developer API Free Tier | **UNAVAILABLE** | Official pricing docs state explicitly: *"Gemini 4 Neon is not available on the Free tier."* Paid tier is `$3.00` input / `$15.00` output per 1M tokens (Standard). |
| Gemini 4 Neon via Jio Google AI Pro in **Antigravity CLI (`agy`)** | **UNAVAILABLE** | Measured live via `agy models` on `agy.exe 1.6.7`: only Helium and Hydrogen listed; Neon absent. Partner/promotional bundles are excluded from paid-Pro Antigravity frontier models. |
| Jio Google AI Pro `$10/mo` AI Studio API credit provisioning | **CONDITIONAL** | Standard paid Google AI Pro includes `$10/mo` API credits; telecom/partner promotional bundles (Jio) are frequently excluded or inconsistent. Owner must check AI Studio without changing/cancelling Jio. |
| Gemini CLI (`gemini`) installed locally | **UNAVAILABLE** | Not installed on `PATH` on this Windows host. |
| Antigravity CLI (`agy 1.6.7`) tool-free execution & image flag | **UNAVAILABLE** | `agy --help` has no `--image` flag and no documented `--disable-all-tools` flag comparable to Codex CLI's `--disable`. |
| Antigravity CLI (`agy 1.6.7`) quota query (`agy usage`) | **VERIFIED** | Works read-only without consuming generation quota (reported `93%` weekly, `95%` 5-hour remaining at inspection time). |
| Consumer Gemini web app automation (for Neon) | **UNAVAILABLE** | Disallowed by policy/product rules (no unofficial auth, no browser automation of consumer chat sites). Manual packet ZIP workflow remains supported. |

---

## 2. Existing Studio v0.4.0 Audit & Measured Facts

### 2.1 Smoke test overhead forensics (`8,961` input tokens vs `15` output tokens)

**Measured facts** (read-only query of `studio/workspace/database/studio.sqlite3` `ai_history`, schema v4):

| Row | Timestamp (UTC) | `input_tokens` | `cached_input_tokens` | `cache_write_input_tokens` | `output_tokens` | `reasoning_output_tokens` |
|---|---|---:|---:|---:|---:|---:|
| 1 | `2027-01-01 02:06:10` | **8,961** | 0 | 0 | **15** | 0 |
| 2 | `2027-01-01 02:06:24` | **8,963** | 0 | 0 | **15** | 0 |

- **Measured VIDYA payload** (`studio/app/ai_queue.py:390`): prompt `"Synthetic arithmetic check. Return answer equal to 2 plus 3."` (59 bytes, ~15 tokens) plus schema `{"type":"object","properties":{"answer":{"type":"integer"}},"required":["answer"],"additionalProperties":false}` (~120 bytes, ~35 tokens).
- **Measured gap**: ~**8,910 input tokens (≈99.4%)** are NOT from VIDYA's prompt or schema.
- **Measured Codex CLI configuration** (`studio/app/generation.py:134–166` vs `codex features list` on `codex-cli 0.180.0`):
  - `generation.py` disables 12 features (`shell_tool`, `unified_exec`, `apps`, `plugins`, `hooks`, `browser_use`, `computer_use`, `view_image`, `image_generation`, `multi_agent_v2`, `multi_agent`, `code_mode`) and passes `--ignore-user-config`, `--ephemeral`, `--no-read-memories`, `--no-subagents`, `--skip-git-repo-check`, `--web-search disabled`, `--sandbox read-only`.
  - However, `codex features list` confirms many other `stable` built-in features remain **enabled (`true`)**, including `incremental_tools`, `incremental_tools_legacy`, `incremental_exec_tools`, `deferred_tool_world_state`, `command_sessions_world_state`, `model_catalog_in_context`, `defer_goal_tools`, `defer_async_user_messaging`, `goals`, `sleep_tool`, `guardian_approval`, `tool_suggest`, `mcp_connection_sharing`, `skill_mcp_dependency_install`, `external_agent_memory_import`, `fast_mode`, `ultrafast_mode`, and `content_item_kinds`.
  - `generation.py` also omits `--ignore-rules`, `--model`, and `--effort`, and does **not** record which model served the smoke test in `ai_history`.

**Hypotheses (not experimentally re-tested to preserve quota — `UNVERIFIED` until authorised):**
1. Codex CLI injects its own coding-agent system prompt, sandbox/safety instructions, workspace/OS context, and tool/protocol schemas for remaining enabled features (`model_catalog_in_context`, `incremental_tools`, `goals`, `sleep_tool`, `deferred_tool_world_state`, `--output-schema` wrapper instructions), accounting for most of the ~8,910 tokens.
2. Calling OpenAI's **Responses API directly via SIWC** bypasses the entire Codex agent harness and should drop fixed per-request overhead dramatically (from ~8.9k tokens down to VIDYA's actual system prompt + schema + evidence). Exact delta is `UNVERIFIED` pending an owner-triggered test.
3. Because `cached_input_tokens` was `0` on both smoke tests run 14 seconds apart, prompt caching did not trigger on that short session (either below minimum prefix threshold or disabled for ephemeral Codex calls — `UNVERIFIED`).

### 2.2 Real Class 6 NCERT chapter (`fecu1-01.pdf`, `doc=2`) inventory bottleneck

**Measured facts** (read-only SQLite query):
- **8 pages**, ALL `Text available`, `0` OCR required, `0` pages reviewed.
- **213 unresolved (`Pending`) items total**:
  - Page 1: **24** (`paragraph: 11`, `figure: 5`, `heading: 3`, `equation: 3`, `in-text question: 2`)
  - Page 2: **30**
  - Page 3: **25**
  - Page 4: **12**
  - Page 5: **32**
  - Page 6: **20**
  - Page 7: **48**
  - Page 8: **22**
- Document-wide item kinds: `paragraph: 98`, `figure: 45`, `equation: 26`, `heading: 20`, `in-text question: 11`, `other: 6`, `activity: 4`, `table: 3`.
- **7 proposed recurring header/footer/margin exclusions** (ALL `Proposed`): `Reprint 2026-27` (8p), `Chapter 1.indd 1` (8p), `10/4/2024 3:18:10 PM` (3p), `2` (7p), `10/18/2024 9:49:27 AM` (5p), `Curiosity | Textbook of Science | Grade 6` (4p side margin), `The Wonderful World of Science` (3p side margin).
- **Chapter boundary**: `ch_1_2` (`The Wonderful World of Science`, pp. 1–8) is already confirmed (`Catalogue · verify title`).

### 2.3 Mandatory manual gates in Studio v0.4.0

| # | Location | Current mandatory human action | Can automate for **private drafts**? | Keep mandatory for **approved export**? |
|---|---|---|---|---|
| 1 | `pipeline.py:55` (`prepare`) | Every selected item must have `status == "Reviewed"` and page `reviewed == 1`. Blocks all 213 items on `doc=2`. | **Yes** — introduce `AutoPrepared` / `AutoExcluded` machine states separate from `Reviewed`. | **Yes** — teacher review/exception sign-off required before publication approval. |
| 2 | `inventory.py:251` (`review_page`) | Manual checkbox + clearing every `Pending`/`Uncertain` item per page. | **Yes** — auto-pass clean pages; escalate only genuine exceptions. | **Yes** (or exception-verified sign-off). |
| 3 | `main.py:349` (`hf_resolve`) | Click Exclude/Keep for each of the 7 repeated header/footer groups. | **Yes** — deterministic rule-based `AutoExcluded` with audit log & undo. | Optional spot-check. |
| 4 | `main.py:428` (`catalogue_queue`) | `auto_process` only triggers for single-chapter download (`if key`), NOT full-book queueing (`key == 0`). | **Yes** — propagate `auto_process` across full-book queues. | N/A |
| 5 | `processing.py:138` (`analyze`) | Auto-chapter assignment gated on `assign_verified == "1"` and non-generic chapter title. | **Yes** — auto-assign draft chapter IDs using PDF title/catalogue/boundary detection. | Verify title before approved export. |
| 6 | `ai.html` / `planner.py:124` | Manual `ai_plan` click, manual `ai_preview` click, per-batch `ai_send` consent checkbox. | **Yes** — one-click chapter/book run with explicit upfront session consent. | N/A |
| 7 | `generation.py:86,134` | Hardcodes `codex-cli 0.180.0`; omits `--model` and `--effort`; blocks `agy`. | **Yes** — switch to direct SIWC Responses API primary + flexible Codex CLI fallback with explicit model/effort. | N/A |
| 8 | `ai_queue.py:490` (`apply`) / `ai_repair` | Manual click to apply each candidate and manually trigger `Missing Content Repair`. | **Yes** — auto-apply schema-valid draft candidates, auto-trigger targeted repair, auto-queue conceptual Odia translation. | **Yes** — keep human comparison before replacing approved drafts. |
| 9 | `pipeline.py:224,301` (`review`, `approve`) | Separate `academic`, `translation`, and teacher `approve` confirmations. | **Never bypass** for `approved` exports; allow `draft` exports cleanly. | **Yes (non-negotiable).** |

---

## 3. OpenAI Direct Integration (Part 2)

| Topic | Status | Details |
|---|---|---|
| Open-source / local app eligibility | **VERIFIED** | OpenAI's SIWC *ChatGPT plan usage* launch specifically supports open-source projects, personal/local tools, and developer utilities. VIDYA Studio fits (open-source Apache-2.0, local loopback app, no impersonation, user-owned local tokens). |
| OAuth 2.0 + PKCE + Dynamic Registration | **VERIFIED** | OIDC issuer `https://auth.openai.com`; authorize `/api/accounts/authorize`; token `/api/accounts/oauth/token`; JWKS `/.well-known/jwks.json`. First login uses `client_id=dynamic_agent_client`, `agent_name_hint="VIDYA Studio"`, and a locally persisted opaque UUID `ext_agent_host_id`. |
| Localhost callback support | **VERIFIED** | Loopback redirect URIs are supported for local/desktop public clients without a client secret. Wildcard redirect URIs are disallowed. |
| Plan usage scopes & consent separation | **VERIFIED** | Identity scopes (`openid`, `profile`, `email`) are separate from plan usage scope `chatgpt.tokens.use.direct`. If user declines plan usage, app must handle gracefully without forcing billing or scraping. |
| Direct Responses API endpoint | **VERIFIED** | `POST https://api.openai.com/v1/responses` with user's OAuth Bearer token, `stream: true`, `store: false`. Zero separate API key needed *when account plan grants eligibility*. |
| Dynamic model discovery | **VERIFIED** | `GET https://api.openai.com/v1/models` with the OAuth Bearer token; filter `visibility == "list"`. |
| `gpt-6.3-astra` capabilities | **VERIFIED** | `1,050,000` context window (`922,000` input / `128,000` output), native text + image inputs, strict JSON Schema structured outputs, `reasoning_effort` values `low`, `medium`, `high`, `xhigh`, `max`. |
| `gpt-6.3-astra` (`low`) on owner's ChatGPT Plus via SIWC | **CONDITIONAL** | Entitled models depend on the signed-in ChatGPT Plus account's server-returned `/v1/models` list. Must verify after owner-initiated SIWC login; never hardcode availability. |
| Python implementation | **VERIFIED** | Standard OAuth 2.0 PKCE + loopback `http.server` + `httpx` streaming SSE client + `pydantic` schema — zero new paid services and no new heavy SDK required (`httpx`, `cryptography`, `pydantic` already in `studio/.venv`). |
| Subscription usage reporting | **VERIFIED** (UI) / **UNVERIFIED** (API headers) | Users monitor consumption in **ChatGPT Settings → Usage**. Exact per-response token/quota header parity via SIWC Responses API is `UNVERIFIED` until an owner-authorised call runs. |
| Educational content generation & automated workloads | **CONDITIONAL** | SIWC Terms permit direct user-facing functionality and plan-limit authorization, require **local-only token storage**, forbid impersonation/credential harvesting, forbid silent API-key fallback, and enforce plan caps (not unlimited). Keep generation user-initiated, rate-limited, checkpointed, and single-user local (no unattended cloud farm or shared multi-user relay). |
| Separate paid API account required? | **CONDITIONAL** | **No**, if the owner's ChatGPT Plus subscription grants `chatgpt.tokens.use.direct` and lists `gpt-6.3-astra`. **Yes**, only if SIWC declines eligibility or owner voluntarily opts into a separate metered API key. |

### Exact supported Codex CLI interface (installed fallback)
- Binary: `codex-cli 0.180.0` at `C:\Users\kumar\AppData\Roaming\npm\codex.cmd` (native `codex.exe` resolved by `generation.native("codex")`).
- Relevant flags confirmed via `codex exec --help`: `-m/--model <MODEL>`, `--effort <LEVEL>`, `--reasoning-summary <auto|concise|detailed|none>`, `--verbosity <low|medium|high>`, `-i/--image <FILE>...`, `--output-schema <FILE>`, `-o/--output-last-message <FILE>`, `--json`, `--ephemeral`, `--ignore-user-config`, `--ignore-rules`, `--no-read-memories`, `--no-subagents`, `--skip-git-repo-check`, `--web-search disabled`, `--sandbox read-only`, `--disable <FEATURE>`.
- **Important finding**: VIDYA's v0.4.0 `generation.py` does NOT pass `-m`, `--effort`, or `--ignore-rules`, and pins `version == "codex-cli 0.180.0"`.

---

## 4. Gemini 4 Neon & Google Subscription Integration (Part 3)

| Topic | Status | Details |
|---|---|---|
| `gemini-4-neon` API capabilities | **VERIFIED** | Unified `1M`-token context window, up to `1M` output/long-decode, text + image inputs (URL, inline base64, or File API), constrained JSON Schema / Pydantic structured outputs, thinking levels (`low`, `medium`, `high`, `xhigh`). |
| `gemini-4-neon` on Gemini API Free Tier | **UNAVAILABLE** | Explicitly excluded in official Gemini Developer API pricing docs (*"Gemini 4 Neon is not available on the Free tier"*). |
| `gemini-4-neon` Paid API pricing | **VERIFIED** | Standard: **$3.00 / 1M input**, **$15.00 / 1M output (incl. thinking)**, implicit cache read **$0.15 / 1M**. Batch/Flex: **$1.50 / $7.50 / $0.075**. Priority: **$5.40 / $27.00 / $0.27**. |
| `gemini-4-neon` via **Jio Google AI Pro** inside **Antigravity CLI (`agy`)** | **UNAVAILABLE** | Live `agy models` on `agy.exe 1.6.7` returned **only** `gemini-helium-{low,medium,high,xhigh}` and `gemini-4-hydrogen-{low,medium,high,xhigh}`. Per Antigravity plan docs, Neon requires a *direct paid* Google AI Pro/Ultra (or eligible device trial / Team / PAYG / Enterprise), excluding partner/promotional telecom trials like Reliance Jio. |
| Preserving the 18-month Jio Google AI Pro bundle | **VERIFIED** (operational warning) | Do **NOT** purchase a direct Google One Pro upgrade on the same Google account or cancel via MyJio — doing so risks permanently forfeiting the remaining Jio promotional entitlement. |
| `$10/mo` Google Developer Program / AI Studio API credits via Jio bundle | **CONDITIONAL** | Directly purchased Google AI Pro plans include `$10/mo` Gemini API/Cloud credits claimed in Google AI Studio. Partner/telecom promo bundles (Jio) are frequently **excluded or inconsistent**. Owner should check AI Studio read-only (do NOT enable paid billing or purchase credits) to verify if credits appear. |
| `gemini-4-neon` via `gemini` CLI | **UNAVAILABLE** | `gemini` CLI is not installed locally. Even when installed, free/consumer auth tiers do not bypass paid-tier gating for `gemini-4-neon` without confirmed API credit/billing entitlement. |
| `agy.exe 1.6.7` non-interactive & schema flags | **VERIFIED** | Confirmed via `agy --help`: `-p/--print`, `--model <id>`, `--effort (none\|low\|medium\|high\|xhigh\|max)`, `--output-format (text\|json\|stream-json)`, `--json-schema <str\|path>`, `--disable-slash-commands`, `--sandbox`, `--settings <json\|path>`, `--print-timeout`. |
| `agy.exe 1.6.7` tool-free mode & image input flag | **UNAVAILABLE** | No `--image` flag and no documented `--disable-all-tools` flag in `agy --help`. `agy` cannot currently satisfy strict tool-free multimodal generation requirements. |
| `agy.exe 1.6.7` quota reporting | **VERIFIED** | `agy usage --json` reports weekly & 5-hour limits without consuming generation quota (observed `93%` weekly, `95%` 5-hour remaining). |
| Using Gemini 4 Neon via **Gemini consumer app** | **UNAVAILABLE** (automation) / **VERIFIED** (manual) | Automating `gemini.google.com` or using unofficial cookies/auth is prohibited. Manual packet ZIP copy/upload into the Gemini app stays fully supported as a zero-extra-cost option! |

---

## 5. Remaining Uncertainties

1. **Owner's ChatGPT Plus SIWC model list (`UNVERIFIED`)**: Exact models returned by `GET /v1/models` — specifically whether `gpt-6.3-astra` with `reasoning_effort="low"` is included under the owner's Plus plan and what rolling/weekly quota applies to long chapter generations.
2. **Exact token overhead of direct SIWC Responses API vs Codex CLI (`UNVERIFIED`)**: Expected to remove ~8.9k tokens of agent harness overhead; requires one owner-authorised smoke call after SIWC implementation.
3. **Jio account's Google AI Studio credit tab (`UNVERIFIED`)**: Whether this specific Jio Google AI Pro account surfaces the `$10/mo` promotional credit inside Google AI Studio without requiring paid billing activation.
4. **Prompt caching threshold on SIWC Responses API (`UNVERIFIED`)**: Whether shared VIDYA system prompts/glossaries achieve cache hits across sequential section calls within one chapter.
5. **OpenAI exact rate-limit headers on SIWC Responses API (`UNVERIFIED`)**: Whether remaining subscription quota/reset timestamps are exposed in HTTP headers or only via **ChatGPT Settings → Usage**.

---

## 6. Official Documentation Links

- OpenAI Sign in with ChatGPT Quickstart: `https://developers.openai.com/siwc/quickstart`
- OpenAI Developers Portal (SIWC & Responses API): `https://developers.openai.com/`
- OpenAI Sign in with ChatGPT Terms: `https://openai.com/policies/` (search *Sign in with ChatGPT Terms*)
- OpenAI Models & GPT-6.3 Astra: `https://developers.openai.com/` (`gpt-6.3-astra` docs)
- Google Antigravity Models: `https://antigravity.google/docs/models.md`
- Google Antigravity Plans, Quotas & BYOK: `https://antigravity.google/docs/plans.md`
- Google Antigravity CLI Reference: `https://antigravity.google/docs/cli.md` (discover via `https://antigravity.google/api/learning-index.json`)
- Google Gemini Developer API Pricing (`gemini-4-neon`): `https://ai.google.dev/gemini-api/docs/pricing`
- Google Gemini API Structured Outputs: `https://ai.google.dev/gemini-api/docs/structured-output`
- Google Gemini API Image Understanding: `https://ai.google.dev/gemini-api/docs/image-understanding`
- Google AI Studio: `https://aistudio.google.com/`
