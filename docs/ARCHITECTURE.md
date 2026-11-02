# WorkBridge — Architecture Documentation

This document describes the software architecture, design patterns, data models, state machines, and component interactions of the WorkBridge freelance marketplace platform.

---

## 1. Architectural Style & Design Principles

WorkBridge is built on a clean, modular monolith pattern using:
- **Application Factory Pattern:** Flask `create_app()` initializes configurations, extensions, database connections, blueprints, context processors, and error handlers.
- **Blueprint Separation of Concerns:** Distinct domain domains (Auth, Jobs, Proposals, Contracts, Messaging, Reviews, Payments, Notifications) are partitioned into isolated blueprints in `routes/`.
- **Domain Services:** Core calculations (ratings, escrow state transitions, notifications) reside in stateless service helpers in `services/`.
- **Singleton Connection Manager:** MongoDB connections are managed via a single, persistent `MongoClient` pool initialized at boot in `database/mongodb.py`.
- **Server-Side Rendered (SSR) Frontend:** Jinja2 templates backed by a consistent Vanilla CSS design system and Vanilla JavaScript micro-interactions (no heavy frontend framework overhead).

---

## 2. Directory Structure

```text
WorkBridge/
├── app.py                  # Flask Application Factory & central entry point
├── config.py               # Environment-based configuration (Dev, Prod, Test)
├── requirements.txt        # Pinned dependencies with production WSGI
├── Dockerfile              # Production container specification
├── Procfile                # WSGI process definition for cloud deployments
├── .dockerignore           # Container build exclusion rules
├── .env.example            # Environment template documentation
├── .gitignore              # Version control ignore rules
├── README.md               # Primary project documentation
│
├── database/
│   ├── __init__.py
│   └── mongodb.py          # MongoDB client singleton, collection accessors & indexing
│
├── routes/
│   ├── __init__.py
│   ├── auth.py             # Registration, login, logout, session lifecycle
│   ├── main.py             # Public landing page, talent discovery, search
│   ├── client.py           # Client dashboard, job creation, applicant review, hiring
│   ├── freelancer.py       # Freelancer dashboard, profile editing, skills management
│   ├── jobs.py             # Public job board, job details, proposal submission
│   ├── contracts.py        # Contract lifecycle, milestones, deliverables submission & download
│   ├── messages.py         # 1-to-1 conversations, AJAX sending, incremental polling
│   ├── notifications.py    # Notification center, mark-as-read, unread counter API
│   ├── reviews.py          # Post-contract ratings (1-5★) & reciprocal feedback
│   └── payments.py         # Simulated escrow workspace, funding, release, invoices & receipts
│
├── services/
│   ├── __init__.py
│   ├── reviews.py          # Rating calculation & eligibility validation
│   ├── notifications.py    # Notification dispatcher & unread counter
│   └── payments.py         # Simulated escrow lifecycle, audit trails & reference numbers
│
├── templates/              # Jinja2 server-rendered templates
│   ├── base.html           # Master layout with navbar, alerts & notification bell
│   ├── home.html           # Landing page
│   ├── explore.html        # Freelancer directory with live search
│   ├── jobs.html           # Job search & filtering
│   ├── job_detail.html     # Public job specification view
│   ├── apply_job.html      # Proposal application form
│   ├── contract_detail.html# Live contract workspace & milestone manager
│   ├── payments.html       # Simulated escrow operations & audit history
│   ├── invoice.html        # Print-ready invoice & receipt document
│   ├── notifications.html  # Notification management center
│   ├── errors/             # Custom error pages (400, 401, 403, 404, 405, 413, 429, 500)
│   └── messages/           # Real-time chat & inbox interfaces
│
├── static/
│   ├── css/style.css       # Unified design system tokens and utilities
│   ├── js/main.js          # Client-side notifications, modals, and interactivity
│   └── uploads/avatars/    # Uploaded user profile avatars
│
├── uploads/deliverables/   # Secure private milestone deliverable files (authenticated access)
│
├── docs/                   # Architectural & operational documentation
│   ├── ARCHITECTURE.md
│   ├── SECURITY.md
│   ├── TESTING.md
│   ├── DEPLOYMENT.md
│   ├── DATABASE.md
│   └── USER_GUIDE.md
│
└── tests/                  # Pytest automated test suites (95 tests)
```

---

## 3. Data Flow & Request Lifecycle

```
[ HTTP Client ]
      │
      ▼
[ Reverse Proxy / Nginx / Load Balancer ]
      │ (HTTPS termination, static files)
      ▼
[ WSGI Server: Gunicorn ]
      │
      ▼
[ Flask Application (app.py) ]
      ├─ Security Middleware (after_request headers)
      ├─ CSRF Validation (Flask-WTF)
      ├─ Session Authentication & Role Guards (@client_required, @freelancer_required)
      │
      ├─► Route Handler (routes/*.py)
      │        ├─► Input Validation & Sanitization
      │        ├─► Domain Logic & Service Helpers (services/*.py)
      │        ├─► MongoDB Operations (database/mongodb.py)
      │        └─► Template Rendering (Jinja2) OR JSON Response
      │
      └─► Central Error Handlers (400, 401, 403, 404, 405, 413, 429, 500)
```

---

## 4. State Machines

### 4.1 Contract State Machine
```
[ Proposal Accepted / Hire Action ]
               │
               ▼
      (pending_acceptance)
         │           │
(accept) │           │ (decline)
         ▼           ▼
      (active)    (declined)
         │
         ├───────────────────────┐
         │ (freelancer submits)  │ (client cancels)
         ▼                       ▼
  (work_submitted) ◄───┐    (cancelled)
         │             │
(approve)│             │ (re-submit)
         ▼             │
    (completed)   (revision_requested)
```

### 4.2 Milestone State Machine
```
[ Milestone Created ]
         │
         ▼
     (pending)
         │
(start)  ▼
   (in_progress)
         │
(submit) ▼
    (submitted) ◄────────┐
         │               │
(approve)├────────┐      │ (re-submit)
         ▼        ▼      │
    (approved)  (revision_requested)
```

### 4.3 Simulated Payment Lifecycle
```
[ Contract Established ]
         │
         ▼
     (pending)
         │ (client funds escrow)
         ▼
      (funded)
         │
         ├─────────────────────────────────┐
         │ (contract completed + approved) │ (contract cancelled)
         ▼                                 ▼
     (released)                       (refunded)
```

---

## 5. Security & Isolation Architecture

- **Role Verification:** Authenticated sessions carry `role` (`client` vs `freelancer`). All mutating endpoints independently check that the active session matches the resource ownership.
- **Contract Boundary:** Contract deliverables, invoices, and payment statuses verify that `session["user_id"] in (contract.client_id, contract.freelancer_id)`.
- **Private Deliverables:** Uploaded milestone files are saved outside the public document root (`uploads/deliverables/`) and can only be downloaded via authorized streaming routes.
