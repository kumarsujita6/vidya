## 0.4.3 implementation update

See the [direct provider guide](V043_CHATGPT_INTEGRATION.md). Generation operates at chapter scope, with one active request and one request per session by default. Local preparation still supports entire books. Grouping creates new external request boundaries without rewriting academic tasks. Planning and authentication never initiate lesson generation. Only an explicit run queues checked requests. Interrupted submissions require reconciliation. Partial validated responses retain complete sections as independent review candidates. No approved export can bypass the existing teacher gate.

# VIDYA Studio v0.4.1 — End-to-End Automation Architecture

**Date:** 2027-01-01  
**Target:** Prepare reliable, zero-bottleneck chapter/book automation for VIDYA Studio while preserving full source traceability, strict model policy, zero silent fallback, and Android v0.2.0 import compatibility.  
**Status:** Design specification (no runtime code changes in this commit). See [AI_PROVIDER_AUDIT.md](AI_PROVIDER_AUDIT.md) for verified provider facts.

---

## 1. Design Principles

1. **Automate preparation and private drafts; gate publication strictly.** Machine work must never stall waiting for 213 manual clicks (`fecu1-01.pdf` measured 24–48 unresolved items per page). At the same time, machine-prepared data must **never** masquerade as human-reviewed.
2. **Preserve immutable raw evidence.** Every extracted line, bounding box, cropped diagram, original PDF, and provider raw response stays archived in SQLite/private storage with exact provenance (`raw_line_ids`, `sourceIds`, `checksum`, `promptVersion`).
3. **Explicit model policy — zero silent substitution.** Only owner-selected authorised academic models (**GPT-6.3 Astra** with `low` reasoning effort, or **Gemini 4 Neon** when entitled) may execute automated academic generation. **Gemini Helium** is strictly forbidden from automatic fallback or silent academic generation.
4. **Minimise token & subscription burn.** Bypass the ~8,910-token Codex CLI agent harness overhead by preferring OpenAI's direct **SIWC Responses API** (`POST /v1/responses`), send cropped visual regions only, skip unchanged checksums, and checkpoint every step.
5. **Android v0.2.0 contract stays untouched.** All exports conform byte-for-byte to `schemas/chapter-v1.json` and `studio/ANDROID_CONTRACT.md` (UTF-8 ≤ `2,097,152` bytes, no `sourceIds`/`latex`/`origin`/`visualRefs`).

---

## 2. Two-Track Status Model (Machine vs Human)

Replace the single blocking `status == "Reviewed"` gate with two orthogonal status tracks on pages, items, tasks, and chapters:

| Entity | Machine track (automated, reversible) | Human track (optional for drafts, mandatory for publication) |
|---|---|---|
| Page | `Unextracted` → `AutoExtracted` → `AutoPrepared` / `Exception` (`OCR REQUIRED`, `corrupted font`, `decode failure`) | `HumanVerified` (checkbox in Inspector) |
| Item | `Pending` → `AutoPrepared` \| `AutoExcluded` (rule-based recurring hdr/ftr/margin) \| `Exception` | `Reviewed` \| `Excluded` (teacher reason) \| `Decorative` |
| Task / Section | `Planned` → `PacketReady` → `DraftGenerated` → `AutoVerified` / `NeedsRepair` → `OdiaTranslated` | `AcademicApproved` + `TranslationApproved` |
| Chapter Export | `draft` export permitted from `AutoPrepared` + `AutoVerified` / `NeedsRepair` | `approved` export strictly requires **100% teacher sign-off** + rights check |

**Hard rule:** An `AutoPrepared` item or `DraftGenerated` block displays a clear **Machine-prepared** badge in the UI and exports exclusively with `translationStatus: "review_required"` (or `"missing"` for EN-only) and mode `draft`. Only explicit teacher action sets `Reviewed` / `approved`.

---

## 3. Automatic Inventory Preparation & Exception-Based Review

Solving the `doc=2` (`fecu1-01.pdf`: 8 pages, 213 `Pending` items, 7 proposed header/footer groups) bottleneck:

```mermaid
flowchart LR
    A["PDF Acquired (Single or Full Book)"] --> B["Page Render & Raw Line Extraction (Immutable)"]
    B --> C["Layout, Multi-Col, Table, Figure, Math, Orientation"]
    C --> D["Auto-Classify Rules Engine"]
    D -->|High/Normal Confidence| E["AutoPrepared (Eligible for Drafts)"]
    D -->|Repeated Header/Footer/Side Margin ≥2p| F["AutoExcluded (Reversible + Audit Log)"]
    D -->|Low Confidence / Anomaly| G["Exception Queue (Teacher Focus)"]
    E --> H["Automatic Section Planner"]
    G -.->|Resolved by Teacher or Flagged Uncertain| H
```

### Deterministic Auto-Exclusion Rules (reversible, auditable)
- Repeated top/bottom zone patterns across ≥2 pages matching print metadata (`Reprint YYYY-YY`, `*.indd`, date/time stamps, standalone page numbers).
- Repeated vertical side-margin runs (`oriented_lines.category == "vertical margin"`) appearing on ≥2 pages (e.g., book title / chapter title running edges).
- Every `AutoExcluded` row stores `rule_id`, `candidate_id`, and `original` text; one click restores it to `AutoPrepared` and marks dependent drafts stale.

### Exception Routing Criteria (what actually asks for human eyes)
Only route an item or page into the compact **Exception Queue** when:
1. Page has `OCR REQUIRED` (no text stream / scanned page).
2. Font/encoding flags legacy or garbled text (`(cid:`, `\ufffd`, `Akruti`/`Shree`/`Kruti`/`Sambad`).
3. Orientation uncertainty (`angle == -1` or unknown glyphs).
4. Table has `uncertain_merges == 1` (ragged/None cells).
5. Figure lacks a linked caption OR matches potential QR/logo/decorative heuristic.
6. Equation has subscript/superscript shift or suspicious extracted symbols (`E = mc 2`, fractions).
7. Cross-page paragraph continuation flagged `Uncertain`.

Clean single/two-column prose, headings, numbered activities, clearly captioned figures, and rectangular tables go straight to **`AutoPrepared`**!

---

## 4. Provider Adapter Architecture

Define one clean `AcademicProvider` protocol in `studio/app/ai_providers/`:

```python
class AcademicProvider(Protocol):
    key: str                      # "openai_siwc" | "codex_cli" | "gemini_api" | "manual"
    def status(self) -> ProviderStatus: ...
    def list_models(self) -> list[ModelInfo]: ...
    def generate(
        self,
        model_id: str,
        effort: str,
        system_prompt: str,
        user_payload: str,
        images: list[ImageAttachment],
        json_schema: dict,
        stop: threading.Event,
        timeout: int,
    ) -> GenerationResult: ...
```

### Concrete adapters (priority order)

| Priority | Adapter | Auth | Authorised Academic Model | Token Overhead | Status |
|---|---|---|---|---|---|
| 1 | **`openai_siwc`** (Direct Responses API) | Official OAuth 2.0 + PKCE + loopback redirect (`dynamic_agent_client`, local opaque `ext_agent_host_id`, scope `chatgpt.tokens.use.direct`) | `gpt-6.3-astra` with `reasoning_effort="low"` (only if returned by `GET /v1/models`) | **Minimal** — no Codex harness (~8.9k overhead eliminated) | Recommended primary build target (`CONDITIONAL` on account model list) |
| 2 | **`codex_cli`** (Fallback native CLI) | Existing `codex` ChatGPT login | Explicit `-m gpt-6.3-astra --effort low` (remove hardcoded `0.180.0` pin; add `--ignore-rules`) | High (~8.9k baseline measured on v0.4.0) | Existing fallback; upgrade flags cleanly |
| 3 | **`gemini_api`** (Optional direct API) | User-supplied `GEMINI_API_KEY` (ONLY if AI Studio shows included credits or explicit opt-in paid billing) | `gemini-4-neon` (`thinking_level="low"` or `"medium"`) | Minimal; supports Batch API (50% off) | Optional future adapter (`UNAVAILABLE` on Free Tier) |
| 4 | **`manual`** (Offline packet ZIP) | None | Owner copies packet to Gemini web app (Neon) or ChatGPT web manually | N/A | Always available; zero cost |
| — | `agy_cli` | Jio Google AI Pro | **Disabled for Neon** (only Helium/Hydrogen returned on Jio bundle; no `--image` / tool-free flag) | — | Engineering/testing only; **never** substitute Helium |

### Security & policy guardrails
- **Local token storage**: SIWC OAuth access/refresh tokens live strictly inside the private Studio workspace keyring/DPAPI-protected file (`studio/workspace/auth/`, excluded from Git, never logged, never committed).
- **Model lock**: Every job stores `requested_provider`, `requested_model`, and `requested_effort`. If unavailable, the job pauses with `ModelUnavailable` — **never falls back to Helium, Hydrogen, or a paid API key without explicit user action.**
- **Explicit session consent**: Even in full automation, launching a chapter/book batch requires one clear consent confirmation showing provider, model, estimated text tokens, image attachment count, and max task cap.

---

## 5. End-to-End Automated Pipeline (Single Chapter or Full Book)

```mermaid
flowchart TD
    S["Select Chapter or Entire Book"] --> D["Acquire / Verify PDFs (SHA-256 Dedupe)"]
    D --> E["Background Page Extraction & Layout (Checkpointed)"]
    E --> P["Auto-Prepare Inventory & Auto-Exclude Headers/Footers"]
    P --> PL["Auto Section Planner (Container & Heading Aware, Budget-Capped)"]
    PL --> G["Generate English Teaching Draft (Authorised Model, Cropped Visuals)"]
    G --> V["Deterministic Coverage & Schema Validator"]
    V -->|Missing sourceIds / Short depth / Unseen visual| R["Auto Targeted Missing-Content Repair (max 1–2 loops)"]
    R --> V
    V -->|Covered / Flag Remaining Exceptions| T["Conceptual Odia Translation Pass (Preserves EN Byte-for-Byte)"]
    T --> EX["Auto Export Private Android v0.2.0 Draft JSON (≤ 2 MiB)"]
    EX --> Q["Optional Human Exception & Teacher Sign-Off"]
    Q -->|All Gates Passed + Rights Confirmed| AP["Approved Bilingual Android Export"]
```

### Key automation mechanics
1. **Full-book `auto_process` propagation**: queueing an entire book links every non-prelims chapter download to the background layout worker automatically (fixing v0.4.0's single-chapter-only gap).
2. **Idempotent content-addressed caching**: every packet stores `checksum = sha256(system_prompt + source_snapshot + image_hashes + model_id + effort)`. Resuming a paused book skips already-completed sections automatically (zero duplicate quota spend).
3. **Structured two-pass generation** (higher quality, lower retry waste):
   - Pass 1: Generate rich **English teaching blocks** (`Teacher Master` or selected mode) with strict JSON Schema output and cropped visual attachments only.
   - Deterministic Coverage Check: verify every `AutoPrepared` `sourceId` is mapped in order, numbers/units are preserved, and visual refs match attachments.
   - Pass 1b (Automatic Repair): if any `sourceId` is unmapped or truncated (`continuation: true`), automatically generate a tiny **targeted repair packet** containing *only* missing IDs and merge safely while retaining draft versions.
   - Pass 2: **Conceptual Odia Translation** pass anchored to Pass 1 blocks (enforcing byte-for-byte English/structure/answer-index preservation, keeping `translationStatus = "review_required"`).
4. **Pause, quota handling & restart recovery**:
   - On `429` / `RateLimited` / token expiry / network timeout: commit current checkpoint, transition job to `Paused (Rate limited)` with `retry_after` timestamp if provided, pause remaining queued chapters, and never retry-loop aggressively.
   - On Studio restart: recover all `Running`/`Queued` jobs safely to `Paused`, preserving completed drafts and usage records.
5. **Quota & budget controls**:
   - Configurable **per-session task limit**, **per-chapter token budget**, **image mode** (`crops` default vs `none` vs `pages`), **preferred model/effort**, and **live usage ledger** (recording exact reported input/output/cached/reasoning tokens plus `model_id` and `effort` on every call!).
   - Before each call, estimate input tokens; refuse/split oversized sections instead of wasting quota on truncated responses.

---

## 6. Recommended Implementation Milestones

| Milestone | Scope | Exit criteria |
|---|---|---|
| **v0.4.2 — Auto-Prep & Two-Track Inventory** | Add `AutoPrepared` / `AutoExcluded` / `Exception` states, deterministic bulk header/footer/margin auto-exclusion (reversible), full-book `auto_process` propagation, draft-mode `pipeline.prepare` allowing `AutoPrepared` items while keeping `approved` exports teacher-gated. | `fecu1-01.pdf` (8 pages, 213 items) auto-prepares into clean `AutoPrepared` + `AutoExcluded` + compact `Exception` queue with zero mandatory manual item clicks. |
| **v0.4.3 — OpenAI SIWC Direct Provider** | Implement `OpenAISiwcProvider` (OAuth 2.0 PKCE + loopback redirect + `dynamic_agent_client` + local DPAPI/keyring token storage + `GET /v1/models` discovery + streaming `/v1/responses` + strict JSON Schema + image input + `reasoning_effort="low"` + explicit no-fallback guard). Update `CodexCliProvider` to pass `--model`/`--effort`/`--ignore-rules` and remove hardcoded `0.180.0`. | Verified with mocked OAuth/SSE tests + one owner-authorised smoke test comparing direct SIWC input tokens against the v0.4.0 `8,961`-token Codex baseline. |
| **v0.4.4 — Autonomous Chapter & Book Orchestrator** | End-to-end durable state machine running `extract -> auto_prepare -> plan -> generate_en -> verify -> auto_repair -> translate_or -> export_draft` with pause/resume/cancel, restart recovery, exact per-call `model_id`/token logging, and optional `gemini_api` adapter behind explicit opt-in key check. | Synthetic full-chapter & multi-chapter book run passes end-to-end against mock provider, pauses cleanly on simulated `429`, resumes without duplicate calls, and exports valid Android v0.2.0 draft JSON. |
| **v0.4.5 — Real Chapter QA & Exception UX** | Compact Exception Review screen (only OCR/corrupt/uncertain tables/unlinked diagrams/suspicious math), side-by-side draft vs source view, one-click undo for `AutoExcluded`, and real-device import verification on Android v0.2.0. | Complete Class 6 NCERT *Curiosity* Ch. 1 private draft generated, verified, and imported on approved Android device. |

---

## 7. Operational Safeguards Checklist

- Keep `studio/workspace/auth/`, `sources/`, `database/`, `exports/`, and `backups/` out of Git.
- Never purchase API credits, enable Cloud billing, or upgrade/cancel the Jio Google AI Pro plan automatically.
- Never log Bearer tokens, refresh tokens, `ext_agent_host_id` secrets, or raw API keys.
- Never silently substitute Helium or Hydrogen for Astra or Neon in academic generation.
- Never export `approved` Android chapters without explicit teacher review of coverage, academic accuracy, Odia translation, and redistribution rights.

## v0.4.2 implementation status

Implemented locally in Studio v0.4.2 (schema v5, no external AI calls):
- Dual-track `machine_status` vs human `status` enforced via shared `eligibility.py` (`AUTOMATIC` default, `ASSISTED`, `MANUAL` + per-book override).
- Reversible `auto_exclusions` log with Undo / Restore all and persistent reversal memory across re-runs.
- Canonical `visual_groups` collapsing repeated full-page backgrounds, QR codes, banners, overlapping duplicates, and seamlessly touching tiled raster strips.
- Dedicated **Needs Attention** (`/attention`) queue covering all 13 exception categories with `Critical` / `Warning` / `Information` severities.
- One-click **Prepare Chapter** and checkpointed resumable **Prepare Entire Book** (`book_jobs`) plus **Simple Mode** default teacher workflow.
- Compact checksummed local evidence packages (`evidence_packages`) ready for the v0.4.3 direct ChatGPT (SIWC) provider milestone.

## Implemented 0.4.4 boundaries

This section supersedes earlier aspirational milestone rows. The release implements bounded classroom generation, not an unattended book pipeline. There is no Gemini or paid API fallback. The user saves the profile, prepares the chapter and explicitly selects calls. A second opt-in permits up to two targeted continuation attempts per section in that run, subject to the remaining local request budget. Only verified partial responses with identified gaps and unchanged evidence can enter that path. Review ambiguous submissions before retrying. No background sign-in, restart submission, automatic approval or automatic publication.

The request journal is the recovery authority. Rebuild private section projections from the stored packet and response. Validate combined proposals against full evidence. Separate practice, revision, teacher resources and audits cannot replace a core draft. See [the recovery guide](GENERATION_RECOVERY.md).
