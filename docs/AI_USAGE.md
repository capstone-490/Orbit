# AI Usage

## Overview

This document specifies how AI tools, assistants, and generative models are utilized within this repository.

## AI Tools

- ChatGPT
- GitHub Copilot
- Claude

## AI-assisted features
<!-- identify the feature or task and references the relevant source file, commit, or pull request -->

- `feat:ci` : file:.github/workflows/release-version.yml

## Advisor Login Interface

- Feature: responsive Advisor Login UI with email/password fields, loading and
  error states, workspace-tab toggle, API client integration, and successful
  navigation to the advisor dashboard.
- Source files: `frontend/src/pages/Login.jsx`,
  `frontend/src/services/AuthApi.js`, `frontend/src/styles/Login.css`,
  `frontend/src/App.jsx`, and related navigation and component tests.
- AI assistance: substantial assistance was used to implement and refine the
  frontend feature.
- Verification evidence:
  - `npm run test`: 26 tests passed across 6 test files.
  - Login-focused tests: 5 tests passed, including form input, loading,
    rejected credentials, successful navigation, and the workspace-tab toggle.
  - `npm exec eslint -- src/pages/Login.jsx src/services/AuthApi.js
    src/tests/Login.test.jsx src/App.jsx`: passed.
  - `npm run build`: production build completed successfully.
- Corrections made to AI output:
  - The initial dashboard route was `/`; it was changed so `/` opens the Login
    page and `/dashboard` opens the advisor workspace.
  - The login redirect and Dashboard navbar link were updated to use
    `/dashboard`.
  - The Advisor Workspace and Book A Meeting labels were changed from static
    text to an accessible local toggle that does not navigate to the separate
    booking workflow.
  - The workspace toggle was updated to use supported `tablist` and `tab` ARIA
    roles, and its test was updated to query the tabs by their accessible role.
  - The navigation test was updated to reflect the new dashboard route.

## Advisor Authentication

- Feature: advisor credential validation, signed expiring sessions in an
  HttpOnly cookie, session introspection and logout, protected advisor routes,
  and advisor-scoped client and meeting access.
- Source files: `backend/app/auth.py`, `backend/app/main.py`,
  `backend/app/routers/sessions.py`, `backend/app/routers/clients.py`,
  `backend/app/routers/meetings.py`,
  `frontend/src/components/dashboard/AdvisorLayout.jsx`,
  `frontend/src/components/dashboard/Navbar.jsx`,
  `frontend/src/pages/Login.jsx`, `frontend/src/pages/Clients.jsx`, and
  `frontend/src/services/AuthApi.js`.
- Test files: `backend/tests/test_auth.py`, `backend/test/test_clients.py`,
  `backend/test/test_meetings.py`, `frontend/src/tests/App.test.jsx`,
  `frontend/src/tests/Clients.test.jsx`, and
  `frontend/src/tests/Login.test.jsx`.
- AI assistance: substantial assistance was used to implement and verify the
  backend and frontend authentication flow.
- Verification evidence:
  - Focused backend auth, client, and meeting tests: 26 passed.
  - Frontend test suite: 37 passed.
  - Vite production build completed successfully.
  - Live database/API smoke test passed for login, session introspection, and a
    protected client request using a temporary advisor record that was deleted
    after the test.
- Corrections made to AI output:
  - Browser token storage was replaced with an HttpOnly session cookie.
  - The route-guard test was made asynchronous to await session validation.
  - Direct dependency verification passes explicit header/cookie values rather
    than relying on FastAPI parameter defaults.

## Structured JSON Logging with PII Redaction

- Feature: structured JSON logging for the backend, with automatic PII
  redaction, a UUID `x-request-id` per request, request logging (method, path,
  status code, duration), and safe 500 error handling.
- Source files: `backend/app/logging_config.py`,
  `backend/app/middleware/request_logging.py`, `backend/app/debug/router.py`,
  `backend/test/observability/test_structured_logging.py`, and
  `backend/demo/demo_logging.py`.
- AI assistance: substantial assistance was used to implement the logger,
  middleware, tests and demo, integrated with the existing
  `security/redactor.py`.
- Verification evidence:
  - `python -m pytest test/ -v`: 85 tests passed (26 new, 59 existing).
  - Mutation check: disabling redaction makes 11 logging tests fail, showing
    the tests detect PII leaks.
  - Live run with Uvicorn and curl: a request with a fake email and SIN
    returned a 500 with an `x-request-id`, and the matching log lines showed
    `[REDACTED]` with no PII in stdout or stderr.
- Corrections made to AI output:
  - The logging middleware was first added after CORS, which made 500
    responses lose their CORS headers; it was moved before CORS so the
    frontend can read the error and request id.
  - Error stack traces were too long to read (about 25 library frames); they
    were shortened to our own code with a `location` field, and
    `LOG_FULL_STACK` was added to show the full stack when needed.
  - The test filter was adjusted so log lines from the test client (httpx,
    asyncio) did not cause false failures.

## Priority Actions: Urgent Follow-Ups and AI Suggestions

- Feature: ranked urgent follow-ups in the dashboard's Priority Tasks card, and
  an AI Copilot card with optional next-step suggestions (Approve, Dismiss,
  Refresh) that falls back cleanly when AI is off or unavailable.
- Source files: `backend/app/services/priority_actions.py`,
  `backend/app/services/ai_suggestions.py`,
  `backend/app/api/v1/routers/priority_actions.py`,
  `frontend/src/hooks/usePriorityActions.js`,
  `frontend/src/components/dashboard/DashboardPriorityActions.jsx`,
  `frontend/src/components/dashboard/DashboardAiCopilot.jsx`, and
  `docs/priority-actions.md`.
- Test files: `backend/tests/test_priority_actions.py` and
  `frontend/src/tests/DashboardPriorityActions.test.jsx`.
- AI assistance: substantial assistance (Claude) was used for the backend,
  frontend and tests.
- Verification evidence:
  - Backend priority actions tests: 26 passed. Frontend: 45 passed.
  - Manual test with the local database and a local Ollama model, including
    both AI fallback states. Client names and contact details are never sent
    to the AI.
- Corrections made to AI output:
  - Moved the section into the Priority Tasks card to match the Figma design.
  - Added session caching so suggestions aren't regenerated on every visit.
  - Fixed the test file extension (`.js` to `.jsx`) and mocked the new hook in
    `AdvisorDashboard.test.jsx` so its fetch-count test still passes.


## Client meeting rescheduling

- Feature: stores the Google Calendar event ID and a hashed one-time manage
  token on v1 meetings, updates calendar invites when meetings move, and lets
  clients view and reschedule through a public token link. Booking confirmations
  include the meeting time, Meet URL, and client manage link when an email
  provider is configured.
- Source files: the v1 meetings and Google Meet routers, request logging, the
  Alembic migration, `BookingApi.js`, `ManageBooking.jsx`, the booking
  confirmation modal, related date/time booking components, shared booking
  email service, advisor meeting notices, and local CORS configuration.
- Test files: request logging, v1 meeting and Google integration tests, the
  real-database reschedule integration tests, and frontend Booking API/manage
  page tests.
- AI assistance: substantial assistance was used for backend, frontend, and
  test changes.
- Verification: backend Ruff lint (excluding the Windows-mounted-file EXE002
  warning), Ruff format, and MyPy passed; all 585 backend tests passed against
  the compose.test PostgreSQL database. Frontend Biome checks on changed files,
  ESLint, production build, and all 370 Vitest tests passed. The repository-wide
  `pnpm check` still reports pre-existing formatting errors in unrelated files.
- Booking confirmations go to the client and advisor. Client reschedules email
  both the client and advisor after the database transaction commits. Notices
  include the client, meeting time, and current Meet link when available; client
  notices also include the manage link.
  When no email provider is configured, the service logs a warning without
  logging the email body or secret manage token. If Resend fails, configured
  SMTP is tried as a fallback.
- The shared email service is covered by mock-based tests; delivery to an
  actual inbox depends on valid local SMTP or Resend configuration. The local
  CORS change was checked with a browser-origin preflight and advisor API call;
  both returned success. The focused backend suite passed (117 tests), Ruff
  lint passed excluding the Windows-mounted-file EXE002 warning, and Ruff format
  passed.

## Public booking reschedule/cancel confirmations and UI redesign

- Feature: after a client successfully reschedules or cancels a booking, an
  accessible confirmation dialog states the outcome and shows the session type
  and appointment details. The public Reschedule / Cancel page was also
  redesigned with improved layout, spacing, hierarchy, responsive behavior,
  and a distinct but restrained destructive cancel action.
- Source files: `frontend/src/pages/BookMeeting.jsx` and
  `frontend/src/styles/BookMeeting.css`.
- Test files: `frontend/src/tests/booking_test/BookMeeting.test.jsx`.
- AI assistance: below 50% AI-generated. AI was used to assist with the
  confirmation dialogs, visual redesign, and related tests; the changes were
  reviewed against existing booking behavior and accessibility needs.
- Verification evidence:
  - Booking UI tests verify both successful cancellation and rescheduling
    dialogs, including session type, date/time, duration, meeting mode, and
    dismissal.
  - Frontend lint and production build passed; the redesigned page was checked
    at desktop and 390px viewport widths.
- Corrections and review refinements:
  - Kept the existing booking API calls, token handling, routing, and
    reschedule/cancellation workflows intact; confirmations appear only after a
    successful response.
  - Used a labeled native dialog with a clear completion action and appointment
    details rather than relying on a generic success message.
  - Kept cancellation visually identifiable as destructive without making the
    rest of the page aggressive.

## Client meeting reminder emails

- Feature: sends a reminder for confirmed meetings starting within 24 hours.
  It covers public bookings and advisor-created client meetings with an email
  address. Presentation-specific guidance is used when available; other
  meetings use their title and agenda. The email includes a trusted Google Meet
  link when appropriate and an `.ics` invite. Public bookings use the
  prospect-selected timezone; advisor-created meetings use the advisor profile
  timezone. Cancelled, completed, and deleted meetings are excluded. Claims are
  persisted per meeting and scheduled start, and failures have bounded retries
  with stale-claim recovery.
- Source files: `backend/scripts/meeting_reminder_worker.py`,
  `backend/app/services/booking_emails.py`,
  `backend/app/services/email.py`,
  `backend/app/infrastructure/tables.py`, and
  `backend/migrations/versions/c91f8e2a4d73_add_booking_reminder_tracking.py`,
  `backend/migrations/versions/b87e5c4d2a19_add_booking_reminder_retries.py`,
  `backend/migrations/versions/a261ea90689c_merge_reminder_and_client_presentation_.py`,
  and `backend/migrations/versions/fabc79b1c40d_track_reminders_for_all_client_meetings.py`.
- Test files: `backend/tests/test_booking_reminders.py`,
  `backend/tests/test_meeting_reminder_worker.py`,
  `backend/tests/test_email.py`, and the reminder-worker integration test in
  `backend/tests/integration/test_repositories.py`.
- AI assistance: below 50% AI-generated. AI assistance was used to implement
  and test the reminder worker, presentation-specific email content, calendar
  invite, and delivery tracking; the changes were reviewed and refined.
- Verification evidence:
  - The focused reminder-worker integration test passed (1 test). It verifies
    that cancelled and out-of-window meetings are skipped and that running the
    worker again does not send a duplicate.
  - The CI-equivalent full backend test suite passed (1,088 tests). It measured
    94.90% coverage for the reminder worker module.
  - Reminder-worker tests cover failed delivery recording, database
    retry/backoff and retry limits, stale-claim recovery, invalid scan times and
    polling intervals, duplicate claims, and engine cleanup.
  - Unit tests cover all five presentation templates, Meet link and `.ics`
    contents, daylight-saving/time-zone formatting, rejection of untrusted
    meeting URLs, phone/in-person wording, SMTP text calendar attachments,
    and logs that omit client details.
  - Email delivery is mocked in tests; no live email delivery or inbox demo was
    performed. In runtime, the shared email service uses Resend when
    `RESEND_API_KEY` is configured. Reminders do not fall back to SMTP after a
    Resend provider error.
- Corrections and review refinements:
  - Kept external email delivery mocked in tests to avoid sending real
    messages, while using the shared Resend-capable email service in runtime.
  - Changed SMTP text attachments to decode UTF-8 bytes before passing them to
    `EmailMessage`, and removed the charset parameter from the attachment's
    content-type parameters.
  - Added bounded retries and stale-claim recovery, and handled unexpected
    delivery errors per reminder so one failure does not stop the batch.
  - Added meeting-mode-specific instructions and the calendar invite organizer.
  - Expanded reminder selection from public bookings to all scheduled client
    meetings, and migrated existing reminder claims to meeting IDs to preserve
    deduplication for previously tracked bookings.
  - Added a persisted, unique claim keyed by booking and scheduled start so
    concurrent worker runs cannot send duplicate reminders.
  - Restricted meeting links included in email and calendar invites to trusted
    Google Meet URLs; otherwise, the email tells the client their advisor will
    share the link separately.
- Reference: commit
  [`5faad1a4ed3f1676b57ed9f642ce8bb0827d5abc`](https://github.com/capstone-490/Orbit/commit/5faad1a4ed3f1676b57ed9f642ce8bb0827d5abc).
  Pull request: #274.

## AI Gateway (Ollama with OpenAI-compatible fallback)

- Feature: one AI gateway that every model call goes through. It masks the
  payload before sending, blocks requests that still contain an email, phone
  number or SIN, tries Ollama first and an OpenAI-compatible API second,
  retries transient errors, supports a JSON mode for structured replies, and
  fails with a clean error and PII-free logs. Dashboard AI suggestions now go
  through the gateway.
- Source files: `backend/app/services/ai_gateway.py` (new),
  `backend/app/services/ai_suggestions.py`,
  `backend/app/api/v1/routers/priority_actions.py`,
  `backend/app/core/security/anonymizer.py` (placeholder check), `.env.example`,
  `compose.yml`, `backend/README.md`, `docs/priority-actions.md`.
- Test files: `backend/tests/test_ai_gateway.py` (new),
  `backend/tests/ai_fakes.py` (new), `backend/tests/test_ai_suggestions.py`,
  `backend/tests/test_priority_actions.py`,
  `backend/tests/security/test_anonymizer.py`.
- AI assistance: substantial assistance (Claude) was used for the gateway,
  the AI suggestions refactor, the placeholder check fix, the tests and the
  docs. All code was reviewed and verified as below.
- Verification evidence:
  - Full backend suite (`make test-be`): 759 passed. Ruff check and ruff
    format pass.
  - A test scans `backend/app` and fails if any module other than the gateway
    calls a model endpoint or imports a model SDK.
  - Live end-to-end test with Ollama (llama3.2): the captured outgoing request
    contained only placeholders; dashboard suggestions showed real client
    details restored; fallback to the OpenAI-compatible provider, timeout
    handling and "both providers down" were confirmed in the logs and UI; a
    log search for client details returned nothing.
- Corrections made to AI output:
  - A fallback test scripted only one Ollama failure, so the retry succeeded
    and the fallback was never reached; the script now fails twice.
  - A log test read `caplog.text`, which omits structured fields; it now
    checks the log records directly.
  - Live testing showed llama3.2 often replied in the wrong JSON shape, so
    suggestions showed "unavailable"; added a JSON mode to the gateway and a
    more forgiving reply parser.
  - Live testing showed the model invented a `[DATE_…]` placeholder that was
    shown to the advisor; the unknown-placeholder check now catches any
    placeholder-shaped token, not only known kinds.

## Automated AI Privacy Regression Tests

- Feature: automated privacy regression testing that intercepts outgoing AI HTTP requests and independently checks them for known synthetic client PII. Covers primary and fallback providers, retries, provider failures, missing masking, deliberate masking bypasses, and database-backed synthetic clients.
- Source files:
  - `backend/app/core/security/anonymizer.py`
  - `backend/app/services/ai_gateway.py`
  - `backend/app/services/ai_suggestions.py`
  - `backend/app/api/v1/routers/priority_actions.py`
- Test files:
  - `backend/tests/fixtures/ai_privacy.py`
  - `backend/tests/security/privacy_assertions.py`
  - `backend/tests/security/test_privacy_assertions.py`
  - `backend/tests/security/test_ai_privacy.py`
  - `backend/tests/integration/test_ai_privacy_db.py`
- AI assistance: substantial assistance (ChatGPT) was used to design and implement the HTTP interception fixture, privacy assertions, regression tests, and database integration test.
- Verification evidence:
  - Initial focused regression suite: 32 passed.
  - Database-backed privacy regression: 1 passed.
  - Full backend suite using the isolated Compose test environment: 924 passed, 4 failed.
  - Mutation testing confirmed that bypassing masking causes the privacy regression test to fail with the leaked field name. Restoring masking makes the test pass again.
  - Existing CI automatically discovers the regression tests for pull requests targeting main.
- Corrections made to AI output:
  - Replaced the original demo client fixtures with the repository's existing deterministic synthetic clients.
  - Converted synthetic client UUIDs to strings to support JSON serialization.
  - Adapted the HTTP interception fixture to support both Ollama and OpenAI-compatible provider responses.
  - Added independent regression tests for privacy gaps discovered during gateway integration.
- Known limitations:
  - HTTP interception covers the standard HTTPX transports exercised by the tests. It does not independently guarantee coverage of every possible future AI integration.
  - The privacy scanner detects known synthetic client details and supported formatting variations; it does not guarantee detection of arbitrary or previously unknown personal information.
  - The legacy client table does not store dates of birth, so date-of-birth masking is verified through synthetic gateway inputs rather than the legacy priority actions database path.
  - Known-client PII validation of system prompts depends on the supplied masker implementing the detection method. The existing regex-based gateway safeguards remain in place.
  - Updated remote CI verification is pending.
## Client Protection Needs and Actionable Issues

-Feature: allows advisors to manage client protection needs and identify potential financial risks through automatic rule-based flags for insufficient emergency savings, high-interest debt, and monthly cash flow. This helps advisors better understand their clients' financial situations, identify areas that require attention, and prioritize follow-up actions
- Source files: `backend/app/api/v1/routers/protection_needs.py`, `backend/app/api/v1/routers/actionable_issues.py`, `ProtectionCard.jsx`, `ProtectionForm.jsx`, `ActionableIssuesCard.jsx`, `ClientOverview.jsx`, related API services, CSS files, and Alembic migration.
- Test files: `test_protection_needs.py`, `test_actionable_issues.py`, `test_migration_graph.py`, `ProtectionApi.test.js`, `ProtectionCard.test.jsx`, `ProtectionForm.test.jsx`, `ActionableIssuesApi.test.js`, `ActionableIssuesCard.test.jsx`, and `ClientInfo.test.jsx`.
AI assistance: ChatGPT was used to help with implementation, code suggestions, debugging, UI styling, and writing tests. The suggested code was manually reviewed and adapted to follow the existing project structure and feature requirements.I also verified how the backend logic, database, and frontend components work together

Verification evidence:
  - Backend protection needs and actionable issues tests: 33 passed.
  - Migration graph tests: 2 passed.
  - Frontend protection needs and actionable issues tests: 37 passed.
  - Backend Ruff checks passed, excluding the Windows-specific EXE002 warning.
  - The database migration was successfully applied and verified.
  - The features were manually tested through the client overview page.

Corrections made to AI output:
- Reviewed the existing database schema and adapted the migration and API endpoints to follow the project's architecture and advisor access restrictions
- Refined the financial rules to prevent incorrect flags when financial information is missing
- Changed the emergency fund calculation to use actual savings and monthly expenses from the financial snapshot
- Identified and fixed test failures caused by integrating the new API services into the existing client overview page
- Adjusted the protection needs form and cards to match the original UI mockup and existing components

## Conflict Dataset (Part 1)

- Feature: a labelled dataset of 30 synthetic cases for testing the
  reconciliation engine. Each case pairs a stored record or an agent proposal
  with a second agent proposal. It is labelled stale, duplicate, conflict or
  no_conflict and has the expected action and an explanation. The dataset is
  built from the synthetic data generator using a fixed seed, so rebuilding it
  always gives the same file .
- Source files: `backend/scripts/conflict_dataset/build.py`, `common.py`,
  `stale.py`, `duplicate.py`, `conflict.py`, `no_conflict.py`,
  `backend/tests/fixtures/conflict_dataset/v1.json`, and
  `docs/conflict-dataset/LABELS.md`.
- Test files: `backend/tests/unit/test_conflict_dataset.py`.
- AI assistance: substantial assistance was used for the builder
  script, the tests, and the label definitions. All code was reviewed and verified as below.
- Verification evidence:
  - `python -m scripts.conflict_dataset.build --check`: the saved
    `v1.json` matches a fresh build before and after the split, so moving the
    code did not change the dataset.
  - `pytest tests/unit/test_conflict_dataset.py`: 9 passed.
  - Ruff check and ruff format pass on `scripts/conflict_dataset`.
- Corrections made to AI output:
  - I changed the dataset from data imports to match Orbit: agents propose changes, and the reconciliation engine checks those proposals before the advisor approves them, using the four labels agreed
    with the team.


## Advisor availability API

- Feature: v2 routes under `/api/v2/availability` that let advisors set when
  they can be booked. There are no new tables: everything is stored in the
  existing `availability_rules` and `availability_overrides` tables.
  - A default weekly scheme (for example weekdays 9:00–12:00 and 12:30–17:00)
    with no start or end date: `GET` and `PUT /default`.
  - Different hours for a whole month or week: `PUT` and `DELETE
    /months/{YYYY-MM}` and `/weeks/{date}`.
  - Different hours for a single day: `PUT` and `DELETE /days/{date}`.
  - A ready-made vacation preset that can be applied to a day, week or month.
  - One-off breaks within a day: `POST` and `DELETE /days/{date}/breaks`.
  - `GET /availability?start&end` returns the advisor's hours for up to 93
    days as a list of groups such as
    `{type: "normal", availability: [[9, 12], [12.5, 17]], dates: [...]}`.
    Dates with the same hours are grouped together, and each group's type is
    `default`, `normal` (custom hours) or `vacation`.
  - Precedence: a day's own settings win over a week, a week wins over a
    month, and a month wins over the default.
  - Time already taken by booked meetings is removed from the returned hours.
  - Changes to dates in the past are rejected with a 422.
- Source files: `backend/app/api/v2/routers/availability.py` (new),
  `backend/app/services/availability.py` (new `rules_for_date`, which picks
  the scheme that applies to a date), `backend/app/api/v2/router.py` (adds the
  router), and `backend/app/dependencies/advisor.py` (new
  `get_current_membership`, which links a v1 advisor login to a v2
  organization and membership, creating them on first use).
- Test files: `backend/tests/integration/test_availability_api.py` (new).
- AI assistance: substantial assistance (Claude) was used to design the
  storage approach and to write the routes, the service change, the advisor
  dependency and the tests.

- Verification evidence:
  - All 815 backend tests passed against a PostgreSQL test database, at 93.97%
    coverage. Ruff lint, Ruff format and MyPy passed.
  - Checked manually in the local dev stack by setting default hours, a
    vacation day and custom hours for a day, then reading them back.

- Corrections made to AI output:
  - The first version only worked with v2 logins, so the v1 advisor login
    returned an error. `get_current_membership` was added to fix this.
  - Replaced a `zip` over neighbouring items with `itertools.pairwise`
    (Ruff RUF007).
  - Fixed MyPy errors in `advisor.py` by keeping the database row and the
    returned ids in separate variables.
  - A test meeting failed a database check until it was given an organizer.

### Frontend  port to API v2 & Legacy v1 Decommissioning (PR #255)

AI assisted in designing and executing the single-shot cutover of the React frontend (`frontend/src/`) from the legacy v1 endpoints and dual-version `FlaggedView`/`src/v2/` staging setup to a unified API v2 architecture. Specifically, AI generated the consolidated `src/api/*` client layer (cookie credentials, `204` handling, and FastAPI string/422 error parsing), centralized v2 snake_case enums and validation helpers in `src/constants/enums.js`, and refactored authentication, routing, client profiles, versioned financial snapshots, unified tasks/follow-ups with optimistic locking (`expected_version`), advisor calendar/availability, and token-scoped two-phase public booking.

Wiring the read path for immutable archived note versions across the v2 backend layers (`NoteHistoryEntry` domain entity, `AbstractNoteRepository.list_history` and `NoteService.list_note_history` enforcing tenant context) and connecting `ClientNotes.jsx` to display archived versions in `ClientNoteHistoryDialog`

Verification:

- Updated and executed the full Vitest frontend suite (9 API unit test files and 30 component/page test files, covering happy paths, validation errors, `409` conflicts, `404` empty states, and `AbortController` cancellation).
- Verified zero lint errors with `pnpm check`, verified production bundling with `pnpm build`, and manually tested end-to-end flows across Auth, Clients, Financial Snapshots, Notes, Tasks, Follow-Ups, Availability, Calendar, and incognito Public Booking with DevTools confirming all traffic hits /api/v2/*
- Verified backend cleanup with `ruff check`, `mypy`.
- Verified OpenAPI registration at /docs, tested end-to-end (create note -> edit note to archive version 1 -> fetch history), and covered both the API client and UI history dialog.
- Verified backend style and types via ruff and mypy

## Client Stage Presentations

- Feature: presents a shared catalog of four standard stage presentations in a
  client's Documents tab, tracks each client's status and completion date, and
  restricts status access to the owning advisor.
- Source files: `backend/app/api/v2/routers/client_presentations.py`,
  `backend/app/services/client_presentations.py`,
  `backend/app/infrastructure/repositories/client_presentation.py`,
  `backend/app/api/v2/router.py`,
  `backend/migrations/versions/71e8c35a9d42_client_presentations.py`,
  `frontend/src/components/client_profile/ClientDocuments.jsx`,
  `frontend/src/api/client_presentations.js`, and
  `frontend/src/styles/Clients.css`.
- Test files: `backend/tests/test_client_presentations.py`,
  `backend/tests/test_client_presentations_migration.py`,
  `frontend/src/tests/ClientDocuments.test.jsx`.
- AI assistance: substantial assistance was used for the API, migration,
  frontend, and tests.
- Corrections and limitations:
  - Completion timestamps use `TIMESTAMPTZ` and are formatted using the
    browser's local date format.
  - Reads and updates are limited to the owning advisor's clients.
  - No canonical deck links were present in the repository; the catalog leaves
    them unset until the shared deck URLs are supplied.

## Client Profile Tasks

- Feature: filters client tasks by presentation and follow-up categories,
  summarizes active tasks, and provides an email link when available.
- Source files: `frontend/src/components/client_profile/ClientTasks.jsx` and
  `frontend/src/styles/Clients.css`.
- Test file: `frontend/src/tests/ClientTasks.test.jsx`.
- AI assistance: substantial assistance was used for the UI changes and tests.

## Client chat (issue #261)

- Feature: US-70a - Ask Orbit, part 1. Adds a client-scoped chat API
  that answers advisor questions using existing client information and notes
  through the masked AI gateway.
- Source files:
  `backend/app/services/client_chat.py`,
  `backend/app/api/v2/routers/clients.py`,
  `backend/app/api/v2/schemas/clients.py`, and
  `backend/app/dependencies/uow.py`.
- Test file: `backend/tests/services/test_client_chat.py`.
- AI assistance: substantial assistance (ChatGPT, 50% or more AI-generated)
  was used to implement the service, endpoint, request and response schemas,
  dependency wiring, automated tests and documentation.

- Verification evidence:
  - All 7 client chat tests passed, covering masking, response restoration,
    advisor authorization, request validation and provider failure handling.
  - All 83 combined client chat, AI gateway and privacy regression tests
    passed.
  - The existing database-backed AI privacy integration test passed against
    seeded data in the isolated Docker test environment.
  - Ruff lint passed.
  - Ruff formatting passed across 245 files.
  - MyPy passed across 244 source files.
  - All GitHub Actions PR checks passed before this documentation update.

- Corrections made to AI output:
  - Corrected import ordering and formatting to comply with Ruff.
  - Preserved the explicit pytest fixture import alias with a targeted
    PLC0414 suppression after removing the alias caused F401 and F811
    linting errors.
  - Re-ran linting and feature tests after correcting the fixture import.

- Security considerations and limitations:
  - Reuses existing advisor authorization and client access restrictions.
  - Restricts client information included in the AI prompt and uses the
    existing masking gateway for external AI processing.
  - Returns a fallback response when the AI provider is unavailable or
    returns an invalid response.
  - The feature is disabled by default because arbitrary free-text content
    may contain PII that the masking infrastructure does not recognize.
  - Demonstrations must use synthetic client data until the privacy
    limitations are reviewed and approved.
  - No conversation history is stored by this implementation.
  - Manual end-to-end endpoint demonstration and stakeholder signoff
    remain pending.

## Reject Empty Task Updates

- Task: reject v2 task PATCH payloads that contain no mutable update fields,
  including payloads containing only `expected_version`.
- Source files: `backend/app/api/v2/schemas/tasks.py`.
- Test files: `backend/tests/test_empty_task_patch.py`.
- AI assistance: GitHub Copilot generated the regression test and assisted with
  the schema validator; the source file is below 50% AI-generated and the new
  test file is 50% or more AI-generated.
- Verification evidence:
  - Before the fix, the focused API tests confirmed both `{}` and
    `{"expected_version": 1}` returned 200 and incremented the task version.
  - An initial full-suite run against the long-running shared test database
    encountered pre-existing seeded-data conflicts (17 failures, 1 error);
    the successful full-suite run used a separate fresh database.
  - The full backend suite passed on a fresh isolated database: 1,133 passed.
  - `ruff check --ignore EXE002 app tests scripts` passed; `EXE002` was
    excluded for existing Windows executable-bit warnings.
  - `ruff format --check` passed for both modified Python files.
  - `mypy` passed with no issues in 258 source files.
- Corrections made to AI output:
  - Ruff's initial format check identified line wrapping in the new test; the
    Ruff formatter applied the required formatting.
- Limitations:
  - All existing frontend `updateTask` call sites were audited and each
    supplies at least one mutable field. This code audit is not a static
    guarantee for future call sites.

