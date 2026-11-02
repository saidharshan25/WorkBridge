# WorkBridge — Security Architecture & Audit Report

This document details the security model, vulnerability mitigation controls, data validation policies, and security audit results for the WorkBridge freelance marketplace platform.

---

## 1. Authentication & Session Security

- **Password Hashing:** Passwords are hashed using Werkzeug's secure hashing framework (`generate_password_hash` with modern algorithms). Plaintext passwords are never logged, stored, or exposed.
- **Session Integrity:** Sessions are managed server-side with signed client cookies. Session payloads only store minimal public identifiers (`user_id`, `role`, `full_name`).
- **Cookie Flags:**
  - `SESSION_COOKIE_HTTPONLY = True`: Blocks JavaScript access to session cookies, mitigating cross-site scripting (XSS) token theft.
  - `SESSION_COOKIE_SAMESITE = 'Lax'`: Defends against Cross-Site Request Forgery (CSRF).
  - `SESSION_COOKIE_SECURE = True`: Enforced in production (`ProductionConfig`), requiring HTTPS connections.
- **Session Invalidation:** Logout explicitly calls `session.clear()` to invalidate the session cookie on both server and client.

---

## 2. Insecure Direct Object Reference (IDOR) Protection

Every endpoint accepting an identifier (`job_id`, `proposal_id`, `contract_id`, `milestone_id`, `notification_id`, `payment_id`) enforces server-side resource ownership:

| Resource | Ownership Rule | Enforcement Mechanism |
|---|---|---|
| **Jobs** | Only the job poster (`client_id`) can edit, close, or review applicants. | `job.client_id == session["user_id"]` |
| **Proposals** | Only the author (`freelancer_id`) can view private bid or withdraw. | `proposal.freelancer_id == session["user_id"]` |
| **Contracts** | Restricted strictly to the hiring client and contracted freelancer. | `session["user_id"] in (contract.client_id, contract.freelancer_id)` |
| **Milestones** | Inherits contract participant authorization. | Checked via parent contract verification |
| **Deliverables** | Download restricted strictly to contract participants. | Participant check before `send_from_directory` |
| **Payments** | Escrow workspace and invoice download restricted to contract participants. | `abort(403)` on unauthorized queries |
| **Notifications** | Queries, mark-read, and read-all operations restricted to current user. | Queried strictly with `{"user_id": session["user_id"]}` |
| **Messages** | Polling and chat restricted to conversation participants. | Strict participant check in DB query filter |

---

## 3. Cross-Site Request Forgery (CSRF) Defense

- **Form Protection:** All HTML forms include `{{ csrf_token() }}` validated by Flask-WTF (`CSRFProtect`).
- **AJAX Endpoints:** State-changing JSON requests sent via XMLHttpRequest or Fetch send the CSRF token in headers (`X-CSRFToken`).
- **Idempotent GET Requests:** No state changes or database mutations are executed inside `GET` route handlers.

---

## 4. Injection & Input Sanitization

- **MongoDB Injection Prevention:** No untrusted JSON objects or operator dictionaries (`$gt`, `$ne`, `$where`) from client inputs are passed directly to PyMongo queries. All IDs are validated through safe ObjectId conversion helpers (`_parse_object_id`).
- **Jinja2 Autoescaping:** All dynamic template variables are autoescaped by default to prevent stored and reflected XSS.
- **Search Sanitization:** User-submitted search keywords are normalized and treated as plain string literals, avoiding dangerous regex execution.

---

## 5. File Upload & Deliverable Security

- **Avatar Uploads:**
  - Allowed extensions: `.png`, `.jpg`, `.jpeg`, `.webp`.
  - Max size: Enforced via Flask `MAX_CONTENT_LENGTH` (16 MB) and application level limits.
  - Storage: Stored under randomized names (`avatar_<uuid>.ext`) in `static/uploads/avatars/`.
- **Milestone Deliverables:**
  - Allowed extensions: `.zip`, `.pdf`, `.docx`, `.png`, `.jpg`, `.txt`, `.csv`, `.mp4`.
  - Private Storage: Uploaded to `uploads/deliverables/`, completely isolated from public web access.
  - Authenticated Downloads: Deliverable files can only be downloaded through `GET /contracts/<id>/deliverables/<id>/download` with verified contract ownership.

---

## 6. HTTP Security Response Headers

All HTTP responses pass through security middleware configured in `app.py`:
- `X-Content-Type-Options: nosniff`: Prevents MIME-type sniffing.
- `X-Frame-Options: SAMEORIGIN`: Defends against clickjacking.
- `X-XSS-Protection: 1; mode=block`: Enables browser XSS filters.
- `Referrer-Policy: strict-origin-when-cross-origin`: Controls referral information leakage.

---

## 7. Secrets & Environment Separation

- **Tracked Code Free of Secrets:** No real database credentials, API keys, or secret tokens are committed to version control.
- **Production Validation:** `ProductionConfig.validate()` executes at boot time and raises an unhandled `RuntimeError` if an insecure default `SECRET_KEY` is detected.
