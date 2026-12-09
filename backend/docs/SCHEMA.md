# MindBridge database and authorization

MindBridge uses FastAPI, SQLAlchemy, Alembic, and MySQL. Authorization is
enforced by the backend on each endpoint and case resource; frontend route
guards are only a user-experience layer.

## Roles

| Role | Server-enforced access |
|---|---|
| `student` | Create cases with per-case department disclosure consent, view only owned cases and their student-visible progress, withdraw department consent |
| `coordinator` | View full details and student identity only for assigned cases, manage status/follow-ups/closure, route cases to provisioned departments |
| `admin` | View redacted case briefs and assign cases to coordinators or provisioned departments; no protected identity or contact details |
| `department_staff` | View only cases routed to the provisioned staff member's trusted department; receive only identity fields authorized by active case consent; send private action requests, but cannot change status or close cases |

Public registration always creates a student and ignores role and department
claims. New student registrations remain pending until email OTP verification.
Existing users and privileged accounts created by trusted provisioning remain
compatible; they are not automatically demoted or forced through student OTP.
Student registration stores the selected Department/Course and current
semester separately from the trusted `users.department` staff-routing field.
Students enter their own Department/Course; it is not used for trusted case
routing.
Existing user and pending-verification records remain compatible with null
academic fields; pending OTP verifications issued before this change can still
complete. No existing profile data is overwritten.
Apply the student academic profile Alembic migration
(`a7f19c42d801_add_student_academic_profile_fields`) manually as part of a
planned deployment. The migration adds nullable columns to `users` and
`pending_email_verifications`; it does not rewrite existing rows.
Create coordinator, admin, and department staff accounts from the backend using
an authorized operator account:

```powershell
cd MindBridge\backend
python provision_user.py --name "Coordinator Name" --email coordinator@example.edu --role coordinator
python provision_user.py --name "Department Staff" --email staff@example.edu --role department_staff --department "Counselling"
python provision_user.py --name "Administrator" --email admin@example.edu --role admin
```

The script prompts for the password, hashes it, and only creates new privileged
accounts. Provisioning passwords must be 12-128 characters and include an
uppercase letter, lowercase letter, digit, and special character. Admins and
coordinators must not be given a department assignment; department staff
require one. Department names are trusted administrative input to this
provisioning command. New staff accounts reuse the case-insensitive canonical
department name already assigned to provisioned staff, when one exists.
Database access and the provisioning host are therefore part of the trusted
provisioning boundary; public registration cannot create staff accounts or
choose a department.

All roles use the shared session-based login and CSRF-protected logout. The
frontend chooses a role dashboard using the user returned by the authenticated
backend; backend role checks remain authoritative. Only the assigned
Coordinator can change case status, add student-visible follow-ups, or close a
case. Closing requires a student-visible outcome. Department action requests
are private to the assigned Coordinator and do not change case status until the
Coordinator acts.

## Production deployment security

Production must be served over HTTPS at both the frontend and API entry points.
Terminate TLS and redirect HTTP to HTTPS at the trusted reverse proxy or
hosting platform; the FastAPI application does not perform that redirect.
Set these backend environment values explicitly:

```text
APP_ENV=production
SESSION_COOKIE_SECURE=true
FRONTEND_ORIGINS=https://mindbridge.example.edu
```

`FRONTEND_ORIGINS` must contain the exact browser origin(s), comma-separated
when there is more than one; do not use a wildcard. Include scheme and port
when non-default, and do not include paths. The backend checks the browser
Origin when refreshing CSRF tokens and uses the same allowlist for
credentialed CORS. Keep the frontend and API same-site (preferably same-origin
behind a reverse proxy) so the session cookie's `SameSite=Lax` policy works
without weakening it. Cross-site frontend/API hosting requires an explicit
security review and is not supported by changing CORS alone.
Outside production, the backend also allows the local Vite origins on ports
5173 and 5174 for `localhost` and `127.0.0.1`. These development origins are
not added to an explicitly configured production allowlist.

Session cookies are `HttpOnly`, `SameSite=Lax`, scoped to `/`, and are marked
`Secure` only when `SESSION_COOKIE_SECURE=true`. Production startup refuses to
run unless `APP_ENV=production` is paired with that secure-cookie setting.
The backend also emits `X-Content-Type-Options: nosniff`,
`X-Frame-Options: DENY`, a restrictive Referrer-Policy and Permissions-Policy,
and a content security policy. HSTS (`max-age=31536000`) is emitted by the API
only when both production settings are active; configure the HTTPS redirect
and HSTS at the frontend host/reverse proxy as well. Do not enable HSTS until
the domain is reliably HTTPS-only.

The production frontend build emits a CSP meta policy that permits the bundled
same-origin scripts, the existing inline style attributes, the Google Fonts
CSS/font origins used by the app, and same-origin API calls. If the frontend
calls a separately hosted API, set `VITE_API_BASE_URL` to that API's HTTPS
origin at build time; the Vite build adds exactly that origin to `connect-src`
and rejects non-HTTPS external API origins. The static frontend host must also
send equivalent CSP response headers including `frame-ancestors 'none'`
(which browsers ignore in a meta policy), plus `X-Frame-Options: DENY`,
`X-Content-Type-Options: nosniff`, Referrer-Policy, Permissions-Policy, and
HSTS after TLS is configured. Review the deployed page's CSP console reports,
font loading, login/session restoration, API requests, and CSRF-protected
updates after every frontend origin or API-host change. API CSP headers secure
API responses; they do not replace the CSP on the HTML document.
After building, run `npm run test:security` from `frontend` to check that the
generated CSP precedes resource tags and permits the actual bundled assets,
font import, and configured API origin. This build check does not replace
browser testing through the production reverse proxy.

Login throttling is in-process. Multi-worker deployments must enforce
equivalent per-account and per-client limits at the trusted gateway or use a
shared rate-limit store. Forwarded client IP headers must be trusted only from
known proxy hops.

## Controlled manual authentication test accounts

Create manual test accounts only in an isolated, non-production database after
confirming `DB_HOST` and `DB_NAME` in the local ignored `.env`. Never copy
production data, passwords, session cookies, or OTP secrets into test
environments. Run the existing provisioning command from `backend`; it prompts
for the password twice without echoing it, validates the password policy, and
stores only the password hash. Generate a unique password in a trusted password
manager for each account; do not put it on the command line or in this
documentation.

Example commands (replace the `.invalid` email addresses and department with
controlled test identities and departments):

```powershell
python provision_user.py --name "Test Administrator" --email test-admin@example.invalid --role admin
python provision_user.py --name "Test Coordinator" --email test-coordinator@example.invalid --role coordinator
python provision_user.py --name "Test Department Staff" --email test-staff@example.invalid --role department_staff --department "Test Support"
```

An existing department staff account establishes the canonical department for
subsequent staff accounts. For local student tests, use the public registration
and OTP flow with a local SMTP catcher; never insert privileged roles through
public registration. Remove manual test accounts through the approved
non-production database maintenance process when no longer needed. The
automated API tests instead create ephemeral users and isolated in-memory
SQLite databases; they are not reusable login accounts.

## Student email OTP configuration

Copy `backend\.env.example` to a local, untracked `backend\.env`. Registration
always requires a syntactically valid email address ending in `.edu.in`.
Optionally set `COLLEGE_EMAIL_DOMAINS` to a comma-separated list of exact
institution domains to restrict registration; every configured domain must
end in `.edu.in`. When the list is blank, all valid `.edu.in` addresses are
accepted. The legacy `COLLEGE_EMAIL_DOMAIN` variable remains supported for a
single institution domain. Matching is case-insensitive and email addresses
are normalized before duplicate checks.

Set `OTP_HASH_SECRET` to a unique random value of at least 32 characters and
keep it outside source control. OTP hashes are keyed with this secret;
changing it invalidates outstanding verification codes.

Configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM_EMAIL`, `SMTP_USE_TLS`, and,
when needed, `SMTP_USERNAME` / `SMTP_PASSWORD`. For safe local testing, use a
local SMTP catcher such as MailHog with its SMTP listener and web inbox. The
API never returns or logs the code. If delivery fails, the pending account
remains unverified and may request a resend after cooldown.

Passwords must be at least 12 characters and include uppercase, lowercase,
numeric, and special characters. They are hashed before storage. Indian mobile
numbers are normalized to `+91` plus the ten-digit number and retained during
profile updates unless a new number is supplied.

New codes expire after five minutes by default, permit five verification
attempts, and can be resent no more than five times with a 60-second cooldown.
The pending verification table stores the name, normalized phone and email,
password hash, keyed OTP hash, expiry, and counters. A successful OTP
verification creates a student user and consumes the pending record.
Resend/registration request limits are process-local; multi-worker deployments
should also enforce email/API limits at a trusted gateway. Existing privileged
accounts provisioned by `provision_user.py` do not use public registration OTP.

## Coordinator assignment and invitations

Admins assign each case by entering a coordinator email. An existing account
is eligible only when its server-side role is `coordinator`; the email field
cannot promote a student or create a privileged account. Existing coordinators
must be provisioned through the trusted backend process. A new email receives a
single-use invitation link and can create a coordinator account only by setting
its own password through that link. The new account is assigned only after
successful activation. Invitation tokens are generated securely and only
their SHA-256 hashes are stored. Reassignment changes the case's
`assigned_coordinator_id`, immediately removing the previous coordinator's
access. Assignment alone never grants access to protected identity or report
text.

The invitation email contains only the case reference and category, plus the
login/dashboard or activation link. It never contains a student identity or
case description. Set `FRONTEND_URL` to the exact frontend origin included in
these links (for example `http://localhost:5173` locally). If unset, the first
configured `FRONTEND_ORIGINS` entry is used, then the local Vite origin.
`COORDINATOR_INVITATION_EXPIRATION_HOURS` controls token lifetime (1-168 hours;
default 72). Existing SMTP variables listed above are required. If email
delivery fails, the API reports failure and cleans up the pending invitation;
it does not claim that the assignment or invitation succeeded.

Revision `9ac0f3e8b241` adds the `coordinator_invitations` table for hashed
tokens, expiry, acceptance, and revocation. It is an additive migration
parented to `7f4a2c9e1d30`; it is not applied automatically. Review the
database's current Alembic revision before applying it through the normal
authorized migration procedure. The existing case assignment field is
reused; no case or user columns are added.

## Department routing

The existing `cases.department` column is the routing assignment; no additional
schema migration is required. The authorized department list is derived from
the distinct department names on securely provisioned `department_staff`
accounts. Admins and coordinators can retrieve that list from
`GET /api/v1/departments`. The application does not define a category-to-
department mapping; the assigned Coordinator selects the provisioned team
based on the category and support needs. The backend canonicalizes the
department name and rejects values without a provisioned staff association.

Admins retain routing permission. Coordinators can route only cases whose
`assigned_coordinator_id` matches their authenticated account, and the
operation requires the session's CSRF token. Routing updates only
`cases.department`; it does not change the Coordinator assignment. Department
case queries compare the routed department to the authenticated staff member's
server-provisioned department, so rerouting immediately removes the case from
the previous team's list. Department responses contain case details and expose
name/email/phone only while the case's recorded consent is active. Staff can
send private messages or closure requests to the currently assigned
Coordinator; they cannot change status or close cases.

Local sequence:

1. Configure a local-only database and the variables above.
2. Apply migrations using the project's normal authorized local procedure:
   `python -m alembic upgrade head`.
3. Start the API from `backend` with `python -m uvicorn main:app --reload`.
4. Start Vite from `frontend` with `npm run dev`.
5. Register with a valid `.edu.in` college address and Indian mobile number,
   open the local mail-catcher inbox, enter the code at `/verify-email`, then
   sign in. Accounts cannot log in before verification.

## Priority-based case management

The existing `cases.priority` column remains the AI-generated advisory label;
it is not used as a safety decision. Priority management adds separate
`severity`, `urgency`, optional `deadline_date`, `priority_score`,
`priority_level`, `priority_updated_at`, `priority_override`, and
`manual_priority` fields, plus assessment status/source, confidence,
explanation, input fingerprint, and assessment timestamp. The
`case_ai_priority_assessments` table retains each prediction/failure for audit.
The original priority migration initializes old rows with `unassessed`,
`routine`, no deadline, score `0`, and level `low`; the schema-repair migration
marks their assessment source as `legacy` and preserves their stored values.
Unresolved legacy rows with unassessed severity are exposed and recalculated as
`awaiting_review`, not Low; the scheduled priority worker also attempts their
first assessment and records an unavailable result for staff review. Resolved
cases retain their stored historical priority. The repair migration also
ensures `case_priority_audits` and safety-escalation actor/timestamp fields
exist.
Coordinator assignment, department routing, and case status transitions remain
unchanged.

The scoring rules are defined by `PriorityScoringConfig` in
`priority_service.py` and can be tuned there:

| Factor | Rule | Maximum |
|---|---|---:|
| Severity | low 10, medium 20, high 30, critical 40 (`unassessed` is not scored) | 40 |
| Urgency | routine 0, soon 8, urgent 17, immediate 25 | 25 |
| Waiting time | up to 2 days 0, 3-7 days 5, 8-14 days 10, 15+ days 15 | 15 |
| Deadline | over 7 days 0, 4-7 days 3, 1-3 days 6, today 8, overdue 10 | 10 |
| Repeated unresolved issue | another unresolved case for the same student and category | 10 |

The score is clamped to 0-100 and classified as Critical (80+), High (60-79),
Medium (30-59), or Low (0-29). Priority assessment reuses
`ai_service.groq_service.get_groq_client()` and its `GROQ_API_KEY` configuration,
using the configured `openai/gpt-oss-120b` model. Groq receives the submitted
category, local category suggestion, and case title/description after common
email, phone, explicit-name, and student-ID patterns are redacted. The response
is validated and includes an advisory recommendation, confidence, explanation,
and reported severity/urgency indicators. The existing score and final level
are still computed from the documented weights; the AI recommendation does not
replace scoring or trigger a verified safety escalation. The existing
assessment-history schema stores the recommendation and indicators in its
explanation text, alongside the scored level, confidence, and assessment
status.

Identifier redaction is best-effort and cannot detect every name or indirect
identifier. Review institutional privacy and data-processing requirements
before enabling live student narratives with the external provider.

Ambiguous or insufficient responses, invalid JSON, missing API configuration,
timeouts, and provider errors remain `awaiting_review`, never Low. Each request
has a 12-second timeout and allows one SDK retry (two attempts total). The
model must not diagnose a student or determine/trigger a verified safety
escalation. Do not send real student cases when testing provider access.

Admins and assigned Coordinators may record human-verified severity, urgency,
and deadlines with a reason. Admins may also set/clear a manual level
override. Recalculations continue to refresh the numeric score but retain the
manual effective level until the override is removed. A verified immediate
safety concern pins the effective level to Critical and score to 100 until
resolution/closure; no AI reassessment can downgrade it. Resolved/closed cases
are not active escalations and retain historical fields/audits.

Admins can set/clear a manual level override. Recalculations continue to
refresh the numeric score but retain the manual effective level until the
override is removed. Priority history records automatic score/level changes,
override changes, escalation trigger, and acknowledgement with previous/new
score and level, previous/new manual level and override state, timestamp, actor
when applicable, and reason.

### Priority API

Admin and Coordinator case lists are ordered by active safety escalation,
priority level, descending score, then oldest unresolved case. Both accept
`priority_level=critical|high|medium|low|awaiting_review`; Admin case listing
also retains its `spam_filter` option. Students continue to use their existing
case endpoints and cannot modify staff priority inputs or overrides.

* `GET /api/v1/admin/cases/priority-statistics`
* `GET /api/v1/coordinator/cases/priority-statistics` (assigned cases only)
* `GET /api/v1/admin/cases/{case_id}` (Admin only; redacted case response,
  for case-specific notification links)
* `GET /api/v1/coordinator/cases/{case_id}` (assigned Coordinator only)
* `GET /api/v1/department/cases/{case_id}` (provisioned department only)
* `PATCH /api/v1/cases/{case_id}/priority-inputs` (Admin or assigned
  Coordinator; requires CSRF and a reason):

  ```json
  {
    "severity": "high",
    "urgency": "urgent",
    "deadline_date": "2026-12-15",
    "reason": "Reviewed with the student and support team"
  }
  ```

  Set `deadline_date` to `null` to remove it. Omitted inputs remain unchanged.
* `PATCH /api/v1/admin/cases/{case_id}/priority` (Admin only):

  ```json
  {"priority_level": "high", "reason": "Administrator review"}
  ```
* `DELETE /api/v1/admin/cases/{case_id}/priority` (Admin only; JSON reason
  body) removes the override and restores the calculated level.
* `POST /api/v1/cases/{case_id}/urgent-escalation` (Admin or assigned
  Coordinator; requires explicit `verified: true` and a reason):

  ```json
  {"verified": true, "reason": "Immediate concern verified in person"}
  ```
* `POST /api/v1/cases/{case_id}/urgent-escalation/acknowledge` records a
  human acknowledgement and reason.
* `GET /api/v1/cases/{case_id}/priority-history` returns the priority audit
  events to an Admin or the assigned Coordinator.

Case-list and priority-action responses include `priority_score`, `priority_level`,
`severity`, `urgency`, `waiting_days`, `deadline_date`, `deadline_status`,
`priority_override`, `manual_priority`, `urgent_escalated`, and
`urgent_acknowledged`. Statistics responses contain the persisted priority
counts, overdue count, unresolved count, and active safety escalation count.
These are database aggregates scoped to all Admin cases or the current
Coordinator's assigned cases.

### Recalculation and deployment

Case creation saves the case before attempting Groq assessment. Assessment
uses an input fingerprint to avoid repeated inference for unchanged text; a
failed request leaves the persisted case available for staff review. Updating
human-verified inputs recalculates immediately; status changes also update
related unresolved cases so a closed repeat no longer inflates their scores.
A background loop recalculates
unresolved cases for waiting-time/deadline changes and checks stored
fingerprints for changed text; it runs
with the existing FastAPI background-loop lifecycle, processes cases in
batches of 200, and defaults to once per hour. Set
`MINDBRIDGE_PRIORITY_RECALC_INTERVAL_SECONDS` to an integer of at least 60 to
change the interval. Use a single application scheduler instance in multi-
worker deployments (or coordinate the setting through the deployment
platform); database row locks prevent concurrent recalculation from producing
duplicate changes on databases that support `SELECT FOR UPDATE`.

Apply the additive schema changes from `backend` using the existing database
configuration:

```powershell
python -m alembic upgrade head
```

No new package is required. The regular test suite uses in-memory SQLite;
SQLite ignores row locks, while production MySQL enforces them. The
`8a7c4d2e9f10` repair migration adds missing case priority columns/indexes and
the AI assessment history table idempotently. It is forward-only to avoid
deleting case history during rollback. Check the target database and take a
backup before applying migrations; containers do not run migrations at startup.

To check actual Groq inference locally, run this from `backend` with the
existing `GROQ_API_KEY` configured in the environment or local `.env`, using
only synthetic text:

```powershell
python -c "from ai_service.priority_assessment import predict_case_priority; print(predict_case_priority(title='Routine coursework question', description='Please explain the assignment deadline.', category='academic', ai_category='academic_support').model_dump())"
```

### Priority notifications

Priority events reuse the existing `notifications` table, authenticated REST
routes, unread count, and cookie-authenticated WebSocket manager. The migration
adds a nullable unique `event_key` to that table for idempotent event delivery.
Priority notification types are `CASE_PRIORITY_CRITICAL`,
`CASE_PRIORITY_UPGRADED`, `CASE_URGENT_ESCALATION`,
`CASE_PRIORITY_REMINDER`, and `CASE_RESOLVED`.

Critical events go to Admins and the assigned Coordinator, if any. High
upgrades go only to the assigned Coordinator. Urgent safety escalations and
case closure go to Admins and the assigned Coordinator. Notification text
contains only the case identifier and priority/event state, never the case
description. Staff links open the case in the existing role dashboard; the
dashboard API continues to enforce Admin/Coordinator case access.

Priority audit rows are dispatched after the case transaction commits.
Notification rows are committed before WebSocket delivery; failed socket sends
are logged and the notifications remain available through REST. Event keys
include the audit transition and recipient, while reminder keys include a
per-case, per-recipient interval window. Reprocessing an event therefore does
not create duplicates.

Critical reminders are sent only to staff with an unread critical alert.
Marking that alert read acknowledges it for that recipient; acknowledging an
active safety escalation also suppresses its reminders. Resolved and closed
cases are excluded. The existing hourly notification reminder loop runs this
check; set `MINDBRIDGE_CRITICAL_REMINDER_INTERVAL_HOURS` to an integer of at
least `1` (default `24`) to change the reminder interval. In multi-worker
deployments, use one application scheduler instance or coordinate scheduling
through the deployment platform.

### Docker and Render

The root `Dockerfile.backend` builds from the repository root so it can include
the existing `ai_service/models` artifacts. `frontend/Dockerfile` builds the
Vite client and serves it through Nginx. Nginx proxies `/api/`, `/ws/`, and
`/health` to the backend for same-origin session cookies and secure WebSockets.
`.dockerignore` excludes local `.env` files, node modules, and the local RAG
cache. No container entrypoint applies migrations.

For local Docker Compose, copy root `.env.example` to `.env` and
`backend/.env.example` to `backend/.env`, fill in local-only credentials, then
run:

```powershell
docker compose run --rm backend alembic upgrade head
docker compose up --build
```

The database, RAG index, and Hugging Face model cache use named volumes. Do not
point this configuration at a production database.

`render.yaml` defines two Docker web services in the same Render region:
`mindbridge-api` and `mindbridge-frontend`. Render does not provide a managed
MySQL database in a Blueprint; provision an external managed MySQL service
compatible with the existing schema, and provide `DB_USER`, `DB_PASSWORD`,
`DB_HOST`, and `DB_NAME`. The backend expects a trusted CA file at
`DB_SSL_CA_PATH` (the image includes the repository's existing `backend/ca.pem`;
confirm it matches the selected MySQL provider). It requires persistent storage
at `/var/data` for the Hugging Face model cache and RAG index. The frontend
proxies to `http://mindbridge-api:10000` over Render's private network.

Set exact `FRONTEND_ORIGINS` and `FRONTEND_URL` values to the frontend HTTPS
origin after Render assigns the service hostname. Supply `OTP_HASH_SECRET`
(Render generates one), `GROQ_API_KEY` for the existing RAG chatbot, and Brevo
SMTP credentials using `SMTP_HOST=smtp-relay.brevo.com`, `SMTP_PORT=587`,
`SMTP_USE_TLS=true`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and `SMTP_FROM_EMAIL`.
Keep credentials in Render environment variables, never in the repository.
The frontend API base remains empty because Nginx proxies API and WebSocket
requests.

Before a production migration, confirm the Render backend's `DB_HOST` and
`DB_NAME`, take a database backup, inspect `alembic current` and
`alembic heads`, then run `alembic upgrade head` from `/app/backend` using a
Render shell or a controlled one-off deployment command. Verify `/health`,
authentication/CSRF, the database schema, API case listing, notifications,
and `/ws/notifications` over `wss://`. Render deployment and database migration
have not been performed from this workspace.
6. Provision privileged local accounts with `provision_user.py` using a local
   database. Department staff must receive a trusted department name.

The Department Portal currently provides existing staff sign-in and explains
the authorized provisioning request process. It intentionally does not create
accounts or department requests; Person 4's Department module must provide an
approved request workflow before self-service access requests can be submitted.

For local HTTP development, set `SESSION_COOKIE_SECURE=false`; production must
set `APP_ENV=production`, use HTTPS, and set `SESSION_COOKIE_SECURE=true`.
The application refuses to start in production mode unless secure cookies are
explicitly enabled. Sessions are stored as token hashes,
expire after eight hours, can be revoked on logout, and require a per-session
CSRF token for state-changing requests. Set `FRONTEND_ORIGINS` to a
comma-separated list of exact trusted origins in production, for example
`https://mindbridge.example.edu`. Wildcards and empty origin lists are rejected.
Login attempts are throttled per account and per IP for a 15-minute window
(five failures per account and 20 per IP). This limiter is process-local;
multi-worker deployments must also configure equivalent throttling at the
trusted reverse proxy or API gateway.

## Password recovery

The public `POST /api/v1/auth/password-reset/request` endpoint always returns
the same generic confirmation for registered and unregistered email addresses.
For registered accounts, it emails a 32-byte cryptographically random token
that expires after 30 minutes. Only its SHA-256 hash is stored in
`password_reset_tokens`; successful use marks it consumed and revokes all of
the user's active sessions in the same transaction as the password update.
`POST /api/v1/auth/password-reset/validate` checks a token, and
`POST /api/v1/auth/password-reset/confirm` changes the password after enforcing
the existing password policy and matching the confirmation. The link carries
the token in its URL fragment, which is not sent in the frontend HTTP request;
the reset page removes it from the visible URL after reading it.

Reset emails use the existing `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`,
`SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, and `SMTP_USE_TLS` settings, and use
`FRONTEND_URL` (or the first configured `FRONTEND_ORIGINS` value) to construct
the reset link. Reset request, validation, and confirmation attempts are
throttled per client IP in-process; multi-worker deployments should also apply
equivalent limits at the trusted reverse proxy or API gateway.

Every case remains linked to its student account internally. At submission the
student chooses Anonymous (the default), Restricted (individual name, email,
phone, and available student-department fields), or Full disclosure. The
existing `case_consents.scope` text stores the level and selected fields;
withdrawal immediately removes profile identity/contact fields from every
department case response. Existing Boolean-era granted records retain their
original name/email/phone scope and are not widened to include student
department. Coordinators assigned to a case can see the full case and student
identity regardless of department consent, and can see the recorded consent
choice. Admin case briefs include category, title, a redacted summary,
submission date, and status, but no student identity/contact fields. No
urgency field currently exists in the case schema. Department-to-Coordinator
action requests are private and are never included in student case progress.
Student progress includes submission, assignment, routing, status, follow-up,
and closure events and is returned only to the case owner.

## Department tasks

A Coordinator assigns concrete work to a department through
`department_tasks`. Tasks are addressed to a department, not to a case's
current routing, and department staff only ever see tasks for their own
provisioned department.

| Table | Purpose |
| --- | --- |
| `department_tasks` | `case_id`, `department`, `assigned_by_user_id`, `title`, `instructions`, `priority` (`low`/`normal`/`high`/`urgent`), `due_date`, `status` (`assigned` → `in_progress` → `completed`, or `cancelled`), `started_at`, `completed_at`, `completed_by_user_id`, `completion_note`, `created_at`, `updated_at` |
| `department_task_events` | Append-only status history: `task_id`, `actor_user_id`, `from_status`, `to_status`, `note`, `created_at` |

Rules enforced by the API:

- Only the Coordinator assigned to the case can create, cancel or reopen its
  tasks; the department must have a provisioned staff account.
- Staff may move a task `assigned → in_progress`, `assigned → completed` or
  `in_progress → completed`. Completion requires a note. Any other transition
  returns `409`.
- A case cannot be closed while it has `assigned` or `in_progress` tasks
  (`409`). Tasks cannot be added to a closed case.
- Department task responses reuse the consent-aware case view: student
  identity fields appear only when the student consented, and the task title
  and instructions are scrubbed of identity values the student did not share.
- Students see only generic `task` progress updates ("Support task
  assigned/completed"); instructions and completion notes are never exposed.

Migration: `e5b2c7d1a904_add_department_tasks.py` (revises `a7f19c42d801`).
Run `alembic upgrade head` against MySQL after pulling this change.

## Existing schema

The current SQLAlchemy models already include the fields needed for RBAC:

- `users`: account role, phone number, and the trusted department assignment
  for staff.
- `pending_email_verifications`: temporary student registration information,
  password hash, keyed OTP hash, expiry, and resend/verification counters.
- `coordinator_invitations`: case-specific invitation email, token hash,
  inviter, expiry, and accepted/revoked timestamps.
- `user_sessions`: hashed session token, CSRF token hash, expiration, and
  revocation timestamp.
- `cases`: student owner, assigned coordinator, trusted department routing,
  case content, status, and identity mode.
- `case_consents`: case owner/grantor, recipient, purpose, scope, grant,
  withdrawal, and timestamps.
- `case_disclosure_audits`: actor, recipient, purpose, decision, reason, and
  timestamp.
- `case_progress_updates`: student-visible status, routing, follow-up, and
  closure outcome updates, kept separate from staff-only requests.
- `department_action_requests`: department messages addressed to the
  Coordinator assigned to that case, with an open/handled/dismissed state.

Alembic revision `3d6b2f9a8c41` additively creates the progress and action
request tables; no existing columns or records are altered. Do not apply this
migration automatically. An operator must review the migration head and apply
it through the normal authorized deployment procedure when ready.

## Safe tests and migration inspection

Backend test collection sets `MINDBRIDGE_TESTING=1` before importing the
application. In that mode the application engine is always in-memory SQLite;
each API test also overrides its database dependency with its own in-memory
SQLite fixture. Tests must not use `test_db.py`, which deliberately connects to
configured MySQL as a connectivity check.

Install backend test dependencies and run the full isolated suite from the
backend directory:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

`test_db.py` does not connect when imported or collected by pytest. Running it
directly is an explicit connectivity check against the configured database and
must not be part of test automation. Inspect the migration graph without
applying changes:

```powershell
$env:MINDBRIDGE_TESTING = "1"
python -m alembic heads
python -m alembic history
Remove-Item Env:MINDBRIDGE_TESTING
```

## Protected API surfaces

| Method | Endpoint | Authorization |
|---|---|---|
| GET | `/api/v1/auth/me` | Authenticated user |
| PATCH | `/api/v1/auth/me` | Authenticated user; name only, with CSRF |
| POST | `/api/v1/cases` | Student |
| GET | `/api/v1/cases`, `/api/v1/cases/count`, `/api/v1/cases/{id}` | Student, owned records only |
| GET/PATCH | `/api/v1/coordinator/cases...` | Coordinator, assigned records only; status updates limited to in-review, in-progress, or closed |
| POST | `/api/v1/coordinator/cases/{id}/updates` | Assigned Coordinator; student-visible follow-up, CSRF required |
| GET/PATCH | `/api/v1/coordinator/action-requests...` | Assigned Coordinator only; CSRF required for decisions |
| GET | `/api/v1/admin/cases`, `/api/v1/admin/coordinators` | Admin, redacted case information |
| PATCH | `/api/v1/cases/{id}/assign` | Admin, coordinator accounts or case-specific invitations; CSRF required |
| POST | `/api/v1/coordinator-invitations/accept` | Public single-use token activation; creates only a coordinator |
| GET | `/api/v1/departments` | Admin or Coordinator; departments of provisioned staff only |
| PATCH | `/api/v1/cases/{id}/department` | Admin or the assigned Coordinator, provisioned departments only; CSRF required |
| GET/POST | `/api/v1/department/cases...` | Department staff, routed department only; contact data is consent-gated; action request POST requires CSRF |
| POST/GET | `/api/v1/coordinator/cases/{id}/tasks` | Assigned Coordinator only; POST assigns a task to a provisioned department, CSRF required |
| GET | `/api/v1/coordinator/tasks` | Assigned Coordinator only; all tasks on own cases, optional `status` filter |
| PATCH | `/api/v1/coordinator/tasks/{id}` | Assigned Coordinator only; `cancel` open tasks or `reopen` completed ones (reason required), CSRF required |
| GET | `/api/v1/department/tasks`, `/tasks/summary`, `/tasks/{id}` | Department staff, own department only; consent-gated identity |
| PATCH | `/api/v1/department/tasks/{id}/status` | Department staff, own department only; `in_progress` or `completed` (note required), CSRF required |
| GET | `/api/v1/notifications` | Authenticated user, own notifications only |

The `/api/v1/cases/{id}` family also includes student-only identity preference,
consent withdrawal, and disclosure-audit operations. Department identity
consent is recorded at case submission; assigned Coordinators may access case
identity, while Department responses include only the selected fields while
consent is active. Unauthorized requests are rejected with `401` when
unauthenticated and `403` when the authenticated role lacks permission. A
resource outside the caller's data scope returns `404` where revealing its
existence would disclose information.

## Role names, staff assignment and internal messaging

### Display names (labels only)
The stored role values never change. Only the labels people see do:

| Stored role | Shown as | Responsibility |
| --- | --- | --- |
| `admin` | Main Coordinator | Receives cases (redacted briefs), invites Department Coordinators by email, sends cases and tasks to departments |
| `coordinator` | Department Coordinator | Invited by email; sees student identity for assigned cases; assigns tasks to individual staff; follows up and closes the case |
| `department_staff` | Department Staff | Claim or receive tasks, mark them In Progress / Completed, message other teams |

The email invitation flow is unchanged.

### Task staff assignment (`department_tasks`)
- `assigned_staff_id` (nullable FK to `users.id`) and `assigned_staff_at`.
- `NULL` means the task is in the department pool: every staff member of that
  department sees it and can claim it.
- Once assigned, only that staff member sees it (plus the coordinators/admin).
- Working on a pool task (Start work / Complete) claims it implicitly.
- Only open tasks can be assigned, reassigned or returned to the pool, and only
  to staff of the task's own department.
- Assignments and claims are written to `department_task_events` as notes.

| Method | Path | Who |
| --- | --- | --- |
| POST | `/api/v1/admin/cases/{case_id}/tasks` | Main Coordinator sends a task to a department (optional `assigned_staff_id`) |
| GET | `/api/v1/admin/tasks` | Main Coordinator, identity-redacted |
| PATCH | `/api/v1/admin/tasks/{id}` | Main Coordinator cancel / reopen |
| PATCH | `/api/v1/admin/tasks/{id}/assignee` | Main Coordinator assigns staff (`staff_id`, or `null` for the pool) |
| PATCH | `/api/v1/coordinator/tasks/{id}/assignee` | Department Coordinator assigns staff |
| GET | `/api/v1/department-staff?department=X` | Admin/Coordinator: staff list for the picker |
| POST | `/api/v1/department/tasks/{id}/claim` | Staff claim a pool task (atomic, first claim wins) |

### Internal messages (`internal_messages`)
One row per recipient (so each person has their own read state); rows from the
same send share `group_id`. A message to the Main Coordinator or to a
department fans out to every member.

| Sender | Can message |
| --- | --- |
| Department Staff | Main Coordinator, other departments, coordinators linked to their department (via a routed case or task) |
| Department Coordinator | Main Coordinator, any department |
| Main Coordinator | Any Department Coordinator, any department |

Students cannot use messaging. A message may reference a case only if the
sender can access that case. Text is redacted per reader: the Main Coordinator
never sees identity or contact details; staff see only the identity fields the
student consented to share.

| Method | Path |
| --- | --- |
| GET | `/api/v1/messages/recipients` |
| POST | `/api/v1/messages` |
| GET | `/api/v1/messages/inbox` (`?unread_only=true`) |
| GET | `/api/v1/messages/sent` |
| GET | `/api/v1/messages/unread-count` |
| PATCH | `/api/v1/messages/{id}/read` |

Migration: `f7c3d9e2b615` (after `e5b2c7d1a904`).
