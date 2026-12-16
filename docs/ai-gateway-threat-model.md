# AI Gateway Threat Model and Privacy Review

**Issue:** [#262](https://github.com/capstone-490/Orbit/issues/262) · **Iteration:** 6 · **Status:** Ready for team review — US-70a merged; selected files match feature branch

**Audit baseline:** `be5944b` (main), static source review; US-70a selected-file comparison against `ed1d73d` (main). No live model calls or tests were executed for this review. Development and demonstrations must use synthetic data only.

## Scope and architecture

This review covers AI requests originating in Orbit, including context selection, masking, provider transport, response validation, restoration and logging. It implements the review requested by ADR-005 in the [architecture wiki](https://github.com/capstone-490/Orbit/wiki/09.-Overall-Architecture-and-Class-Diagrams#adr-005-one-gateway-for-all-ai-calls). The standalone historical proof of concept is inventoried separately. Client chat is reviewed separately using the committed source snapshot supplied for [PR #276](https://github.com/capstone-490/Orbit/pull/276), with merge confirmed by the contributor and selected-file comparison reported below.

## Data flow and trust boundaries

```mermaid
flowchart TD
    subgraph Orbit[Orbit trusted application boundary]
        A[Authenticated advisor] --> B[Feature router and service]
        D[(Client records)] --> C[Scoped context builder]
        B --> C
        C --> G[AI gateway complete]
        G --> M[Request-local masking and final PII check]
        M -->|Blocked| F[Safe unavailable response]
        M -->|Masked messages| P[Provider adapter]
        R[Validate model response] --> U[Restore known placeholders locally]
        U --> V[Advisor reviews answer or suggestion]
        G -. metadata only .-> L[Application logs]
    end
    subgraph Provider[Separate model trust boundary]
        O[Ollama primary]
        E[OpenAI-compatible fallback]
    end
    P --> O
    P -->|Fallback on failure| E
    O --> R
    E --> R
    P -->|All providers fail| F
```

The diagram reconstructs the flow from `backend/README.md` (AI Gateway), ADR-005 and the implementation. A separate masking-guide diagram was not found in the supplied snapshots; replace or reconcile this diagram if the team supplies that guide.

The context builder selects the minimum necessary records. The gateway masks the payload before serialization and checks outgoing messages for email, phone and SIN patterns. `MaskingContext` replaces known names, contact details, addresses, occupations and dates of birth with request-local placeholders; SINs are irreversibly redacted. The original-value mapping remains in the application context and is not sent to the provider. The feature caller validates and restores the response, not the gateway itself. This is reversible pseudonymization, not a guarantee of anonymous data. The separate `TokenStore`/`mask_for_ai` mechanism produces deterministic HMAC-derived synthetic values and is not the same mechanism used by the suggestions gateway path.

## AI call inventory

| Call path | Gateway assessment | Evidence |
| --- | --- | --- |
| Legacy v1 priority-action suggestions | Routed through shared suggestions service | `backend/app/api/v1/routers/priority_actions.py` → `get_suggestions` |
| V2 priority-action suggestions | Routed through shared suggestions service | `backend/app/api/v2/routers/tasks.py` → `TaskService.get_priority_action_suggestions` → `get_suggestions` |
| Shared suggestions service | Calls `AIGateway.complete` with `PerItemMasker` and JSON mode | `backend/app/services/ai_suggestions.py` |
| Ollama and OpenAI-compatible transport | Direct HTTP calls confined to gateway adapters in reviewed application paths | `backend/app/services/ai_gateway.py` |
| US-70a client chat | Gateway usage verified in PR snapshot; merged, selected files match feature branch | [#261](https://github.com/capstone-490/Orbit/issues/261), [PR #276](https://github.com/capstone-490/Orbit/pull/276); `backend/app/services/client_chat.py` |
| Historical standalone POC | Direct Ollama request outside gateway; not an application router | `poc/poc_agent.py`; synthetic-only use, prohibit real client data and migrate or retire before operational use |

Both v1 and v2 routers are mounted by `backend/app/api/router.py`. The v2 task repository scopes candidates by organization, subscription and advisor membership, and joins clients assigned to that advisor. The suggestions payload includes task/follow-up ID, reason/title, planning stage, priority and urgency. It excludes explicit contact fields, but free text and stable task identifiers remain sensitive. Static searches of application code and frontend did not identify another model transport; this is not proof against dynamically constructed endpoints or future integrations.

## US-70a client chat review (PR #276, merged)

`POST /api/v2/clients/{client_id}/chat` requires an authenticated principal. `ClientChatService.answer` calls `ClientService.get_client` and `NoteService.list_client_notes` before any model invocation. The former enforces tenant/subscription lookup and `can_view` authorization; the latter also filters by advisor membership and client ID. The payload includes the question, client name/status/onboarding stage and up to 50 note titles and contents. Contact details, address, occupation and date of birth initialize the local masking context rather than being explicitly included as payload fields. The question is trimmed and limited to 2,000 characters.

The service calls `AIGateway.complete` in a thread pool with a request-local `MaskingContext`. It rejects empty replies and unknown placeholders before restoring known values locally. Gateway errors and ValueError produce a generic fallback. `AI_CLIENT_CHAT_ENABLED` defaults to false; explicit opt-in is required, and no configured provider also yields fallback. This reduces exposure but does not prevent unsafe configuration or unknown free-text identifiers. Keep chat disabled for real client data until privacy controls and provider approval are validated. The system prompt treats notes and questions as untrusted and instructs the model to use supplied facts only; no adversarial injection test or factual grounding guarantee was found in the chat tests. Note count is bounded but total context size is not explicitly bounded by this service.

`backend/tests/services/test_client_chat.py` covers masking of known name/email in question and notes, restoration, scoped note retrieval, denial of another advisor before provider invocation, provider failure, empty/unknown-placeholder replies, absent gateway and question validation. These are mocked service tests, not evidence of a live endpoint or actual provider run. The existing direct-call scanner pattern was applied to the PR snapshot and found no offending application Python modules. No tests were executed in this review. The snapshot's `docs/AI_USAGE.md` still records verification as pending; confirm actual CI/local results and update that record if still pending. The contributor confirmed PR #276 was approved and merged. After fetching main at `ed1d73d`, their `git diff origin/261-client-chat origin/main` restricted to the chat service, client router, client schemas, unit-of-work dependency, chat service tests and `docs/AI_USAGE.md` returned no differences. This establishes equality for those six paths against the current feature branch, not an independent comparison of the entire merged repository against the uploaded archive.

## Threats, mitigations and residual risk

| Threat | Existing mitigation | Residual risk / action |
| --- | --- | --- |
| Identifying details reach model | Known-value masking, regex masking and final regex guard; minimized suggestion payload; same masked messages on retries/fallback | Unknown names, aliases, third-party details, unusual formats, financial facts and stable IDs may identify people. Final payload guard does not independently check known names. Add independent known-value validation and free-text detection; minimize identifiers. |
| Sensitive information in logs | Gateway logs provider/model/attempt/duration and failure category, not prompt or reply; regex redactor for email, phone, SIN | Names, addresses, financial details and external provider logs are not covered by the regex guarantee. Review all feature/error logs and provider retention. |
| Prompt injection in notes or task titles | Static system instructions, JSON payload, suggestion response parsing, allowed task IDs, unknown-placeholder rejection and length/count limits; no model tools in reviewed gateway | Instructions in data may still manipulate output. Explicitly treat records as untrusted data, test adversarial notes, validate grounding and keep advisor review. Chat explicitly treats notes and questions as untrusted data; this instruction is not a security guarantee. |
| Provider outage | Configurable timeouts, bounded retries, fallback, generic error; suggestions return disabled/unavailable without preventing normal dashboard use | Fallback can change processing jurisdiction; cumulative latency may be substantial. Use approved providers only and verify feature fallback. |
| Data leaves Canada/Quebec | Local Ollama supported; fallback optional; masking before transmission | Configurable URLs do not enforce geography, HTTPS or retention terms. Verify actual hosting, subprocessors, contracts and cross-border assessment before real data use. Disable unapproved fallback. |
| Unauthorized client access | V2 authenticated principal, tenant context and advisor-scoped repository query | Chat scoping verified in reviewed source; selected merged files match feature branch; verify legacy route authorization separately; model must never determine access permissions. |
| Incorrect or cross-record output | Per-item placeholder namespaces, task ID validation and rejection of unknown placeholders | A model can still mix non-placeholder facts or hallucinate. Advisor must verify output; test cross-record contamination and grounding. |

## Privacy review: Law 25 and PIPEDA

This is an engineering assessment, not a legal compliance certification. Quebec private-sector privacy law as amended by Law 25 and PIPEDA where applicable require assessment of purpose, necessity, safeguards, accountability and handling of personal information. Masking reduces exposure but does not remove these obligations when data remains identifiable.

- **Purpose and minimization:** limit model inputs to the advisor's authorized task; avoid full client records, unnecessary financial details and persistent identifiers. Confirm appropriate consent or other applicable authority and clear AI-use notices before production.
- **Privacy impact assessment:** assess the AI-enabled information system and any communication of personal information outside Quebec, including elsewhere in Canada, under the Quebec private-sector Act (sections 3.3 and 17 as applicable). Document provider jurisdiction, safeguards and written arrangements before transfer. Canadian hosting alone does not establish compliance.
- **Provider accountability:** verify retention, training use, deletion, access, subprocessors, security and incident notification contractually. PIPEDA accountability for information transferred for processing remains with the organization where applicable.
- **Security and retention:** require approved encrypted transport, least privilege, short-lived masking mappings and documented retention/deletion rules for prompts, outputs and logs. No production data until controls are validated.
- **Transparency and oversight:** explain AI processing and limitations, support applicable access/correction rights, and retain advisor oversight rather than automated financial decisions. Establish incident reporting and response procedures.

References consulted for the statutory assessment requirements and third-party accountability (15 December 2026): [Quebec private-sector privacy Act](https://www.legisquebec.gouv.qc.ca/en/document/cs/P-39.1); [PIPEDA](https://laws-lois.justice.gc.ca/eng/acts/P-8.6/); [Orbit Legal & Ethical Issues](https://github.com/capstone-490/Orbit/wiki/04.-Legal-&-Ethical-Issues); [Orbit Security](https://github.com/capstone-490/Orbit/wiki/13.-Security). See also the [Office of the Privacy Commissioner of Canada guidance on cross-border processing](https://www.priv.gc.ca/en/privacy-topics/airports-and-borders/gl_dab_090127/) and [PIPEDA applicability guidance](https://www.priv.gc.ca/en/privacy-topics/privacy-laws-in-canada/the-personal-information-protection-and-electronic-documents-act-pipeda/r_o_p/02_05_d_26/). Quebec law generally governs provincially regulated private-sector activities within Quebec; PIPEDA can apply to federally regulated organizations and interprovincial or international commercial data flows. Confirm the actual applicable regime and provider arrangements with the privacy owner before production.

## Open gaps and proposed ownership

Named owners are not established by the reviewed source. The following role assignments are proposals for team confirmation, not accepted assignments.

| Gap | Proposed owner | Completion evidence |
| --- | --- | --- |
| Unknown names and other free-text identifiers; independent final known-value guard | Masking/security maintainer | Adversarial synthetic tests and no outgoing known PII on masking failure |
| Stable IDs and sensitive financial context | AI feature maintainers | Explicit field allowlists and minimized request capture |
| Prompt injection and output grounding | AI feature maintainers / US-70a assignee | Adversarial note and cross-client tests; validated outputs |
| Provider geography, TLS, retention and contracts | Infrastructure lead and designated privacy responsible person | Approved provider inventory, documented assessment and configuration restrictions |
| Log coverage and retention | Observability/security maintainer | Synthetic leak tests across feature, gateway and error logs; retention policy |
| Gateway bypass detection beyond current regex scanner; historical POC | Backend/CI maintainer | Expanded scan and POC isolation or migration |
| Chat test-result confirmation | US-70a assignee | Record actual relevant test results and confirm reviewed archive corresponds to merged code if needed |

## Verification evidence and limitations

Existing tests reviewed: `backend/tests/test_ai_gateway.py` (masking, retries, fallback, safe logging and direct-call scanner); `backend/tests/security/test_ai_privacy.py` (HTTP interception, synthetic PII checks, deliberate bypass); `backend/tests/security/test_anonymizer.py` (restoration, SIN redaction, namespace isolation); `backend/tests/integration/test_ai_privacy_db.py` and `test_synthetic_masking_db.py` (database-backed synthetic inputs). The deliberate name-only bypass test demonstrates that a faulty masker can allow a name to reach the provider even though the independent test detects it. The CI workflow runs pytest, but this review has not executed the suite or verified current remote CI results. Existing tests do not establish universal PII detection or legal compliance.

## Sign-off

- [x] Baseline source inventory and threat assessment drafted.
- [ ] Reconcile with original masking-guide diagram if available.
- [x] Verify US-70a gateway routing and scoping in PR #276 source snapshot.
- [x] Confirm US-70a merge and selected-file equality with feature branch (contributor-reported).
- [ ] Confirm actual test results; independently establish archive-to-main equivalence if required.
- [ ] Confirm named owners and provider/privacy assumptions with team.
- [ ] Publish reviewed page to wiki and link from Iteration 6 sprint notes.
- [ ] Obtain team review.

**AI acknowledgement:** AI was used to inspect supplied source snapshots and draft this review.
