# WorkBridge — Modern Freelance Marketplace

**WorkBridge** is a modern freelance marketplace web application built with **Python, Flask, and MongoDB**. It connects hiring clients with specialized freelancers through job postings, proposal management, milestone-based contracts, in-app notifications, reciprocal ratings, and simulated escrow payments.

---

## 1. Project Overview

WorkBridge enables seamless collaboration between:
- **Clients:** Post jobs, review proposals, hire freelancers, manage milestones, review submitted deliverables, fund simulated escrow, download invoices, and leave verified ratings.
- **Freelancers:** Build rich profiles, list technical skills, discover opportunities, submit bids, track milestone deliverables, receive simulated payments, and earn verified reviews.

---

## 2. Main Features

- **Authentication & RBAC:** Session-based authentication with role-based access controls (`@client_required`, `@freelancer_required`) and Werkzeug password hashing.
- **Freelancer Profiles & Discovery:** Searchable directory with keyword, location, and skill matching, profile completion metrics, and avatar uploads.
- **Job Board & Proposals:** Fixed-price and hourly job postings, proposal submissions, rate validations, and duplicate bid prevention.
- **Contracts & Phased Milestones:** Lifecycle-governed contracts with deliverable submission, revision requests, client approvals, and activity audit logging.
- **Simulated Escrow & Invoicing:** Mock escrow funding and release workflow, tamper-proof amounts derived from database contract terms, and printable invoices/receipts.
- **Ratings & Reviews:** Verified post-contract reciprocal reviews with 1–5 star ratings and real-time aggregate rating calculations.
- **In-App Notification Center:** Unread badge in navigation bar, instant notifications for all marketplace events, and mark-as-read actions.
- **Real-Time Messaging:** 1-to-1 conversation history with AJAX sending and incremental polling updates.
- **Secure File Deliverables:** Private storage for milestone files with strict participant download authorization.

---

## 3. Technology Stack

| Layer | Technology | Details |
|---|---|---|
| **Backend** | Python 3.11+ / Flask 3.0 | Application Factory pattern in `app.py` |
| **Database** | MongoDB / PyMongo 4.7 | Singleton connection manager in `database/mongodb.py` |
| **Frontend** | Jinja2, Vanilla CSS, Vanilla JS | Design system in `static/css/style.css` |
| **Authentication** | Flask Sessions + Werkzeug | Scrypt/PBKDF2 password hashing |
| **Security** | Flask-WTF CSRFProtect | Automated CSRF protection on forms and APIs |
| **Testing** | Pytest 9.1 | 96 automated unit, integration, and E2E tests |
| **Production WSGI**| Gunicorn 22.0 | Multi-worker process model with Docker support |

---

## 4. Architecture Summary

WorkBridge follows the **Flask Application Factory** pattern:
- `create_app()` initializes configuration, extensions, blueprints, context processors, and security headers.
- Route handlers are partitioned into domain blueprints (`auth`, `main`, `client`, `freelancer`, `jobs`, `contracts`, `messages`, `notifications`, `reviews`, `payments`).
- Shared domain services (`services/`) manage business rules and validation.
- All database operations utilize a persistent PyMongo client singleton with connection pooling.
- Detailed architecture documentation is available in [`docs/ARCHITECTURE.md`](file:///d:/Workbridge/docs/ARCHITECTURE.md).

---

## 5. Prerequisites

- **Python:** 3.10, 3.11, or 3.12
- **MongoDB:** Community Edition 6.0+ running locally or MongoDB Atlas cluster
- **Git** (for version control)
- **Docker** (optional, for containerized deployments)

---

## 6. Installation & Setup Instructions

### 6.1 Clone the Repository
```bash
git clone <repository-url>
cd WorkBridge
```

### 6.2 Virtual Environment Setup
```powershell
# Windows
python -m venv venv
.\venv\Scripts\activate

# Linux / macOS
python3 -m venv venv
source venv/bin/activate
```

### 6.3 Dependency Installation
```bash
pip install -r requirements.txt
```

---

## 7. Environment Configuration

Copy `.env.example` to create your local `.env`:
```powershell
Copy-Item .env.example .env
```

Configure your `.env` settings:
```env
FLASK_ENV=development
FLASK_DEBUG=True
SECRET_KEY=local-dev-secret-key-replace-in-production
MONGODB_URI=mongodb://127.0.0.1:27017/
MONGODB_DATABASE=workbridge
PORT=5000
```

---

## 8. MongoDB Configuration & Indexing

Ensure MongoDB is running locally:
```powershell
# Windows service
net start MongoDB

# Or mongod daemon
mongod --dbpath "C:\data\db"
```

Database indexes are created **automatically and idempotently** during application boot via `database.mongodb.ensure_indexes()`. See [`docs/DATABASE.md`](file:///d:/Workbridge/docs/DATABASE.md) for index details.

---

## 9. Running the Application

### 9.1 Development Mode
```powershell
python app.py
```
Open your browser at: **`http://127.0.0.1:5000/`**

### 9.2 Production Mode with Gunicorn
```bash
gunicorn "app:create_app()" --workers 4 --threads 2 --bind 0.0.0.0:5000
```

---

## 10. Automated Testing

WorkBridge features **96 passing automated tests** with 100% test pass rate:
```powershell
# Run entire test suite
pytest -v

# Run multi-role end-to-end marketplace workflow
python e2e_workflow.py

# Run specific Phase 6 security & E2E suite
pytest tests/test_phase6_security_e2e_readiness.py -v
```
Detailed test documentation is in [`docs/TESTING.md`](file:///d:/Workbridge/docs/TESTING.md).

---

## 11. Main Routes & Endpoints

| URL Path | Methods | Blueprint | Description |
|---|---|---|---|
| `/` | `GET` | `main` | Landing page |
| `/explore` | `GET` | `main` | Talent directory and search |
| `/jobs` | `GET` | `jobs` | Public job board |
| `/jobs/<id>/apply` | `GET, POST` | `jobs` | Freelancer proposal submission |
| `/client/dashboard` | `GET` | `client` | Client overview and active jobs |
| `/client/jobs/new` | `GET, POST` | `client` | Post new job |
| `/freelancer/dashboard`| `GET` | `freelancer`| Freelancer overview & proposals |
| `/contracts/<id>` | `GET` | `contracts` | Live contract & milestone workspace |
| `/contracts/<id>/payments`| `GET` | `payments` | Simulated escrow workspace |
| `/contracts/<id>/invoice` | `GET` | `payments` | Downloadable project invoice |
| `/notifications` | `GET` | `notifications`| In-app notification center |
| `/health` | `GET` | `app` | Lightweight system health check |

---

## 12. Production Deployment & Docker

Deploy with Docker:
```bash
docker build -t workbridge:latest .
docker run -d -p 5000:5000 --env-file .env workbridge:latest
```
Detailed cloud and Nginx reverse proxy instructions are in [`docs/DEPLOYMENT.md`](file:///d:/Workbridge/docs/DEPLOYMENT.md).

---

## 13. Security Notes

- **Password Safety:** Hashed with Werkzeug; never stored in plaintext.
- **Cookie Flags:** `HttpOnly`, `SameSite=Lax`, and `Secure=True` in production.
- **CSRF:** Flask-WTF tokens enforced on all state-changing requests.
- **IDOR Defense:** Server-side ownership validation on all jobs, proposals, contracts, deliverables, and invoices.
- **HTTP Headers:** Standard security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `X-XSS-Protection`, `Referrer-Policy`).
- Comprehensive security details in [`docs/SECURITY.md`](file:///d:/Workbridge/docs/SECURITY.md).

---

## 14. Known Limitations & Simulation Notices

- **Simulated Escrow:** All payments and escrow transfers are strictly simulated for marketplace demonstrations. No real financial credentials or banking institutions are involved.
- **Single-Host Real-Time Polling:** Messaging updates use lightweight periodic AJAX polling (`GET /messages/<id>/updates`), optimal for single-instance or load-balanced environments without WebSocket infrastructure.

---

## 15. Troubleshooting

- **MongoDB Connection Error:** Ensure MongoDB service is running (`net start MongoDB` or `sudo systemctl start mongod`). Check `MONGODB_URI` in `.env`.
- **CSRF Token Missing / Bad Request:** Ensure cookies are enabled and forms include `{{ csrf_token() }}`.
- **Upload Too Large (413):** Uploads are limited to 16 MB. Choose a smaller file.

---

## 16. Documentation Links

- [Architecture Guide](file:///d:/Workbridge/docs/ARCHITECTURE.md)
- [Security Audit Report](file:///d:/Workbridge/docs/SECURITY.md)
- [Automated Testing Guide](file:///d:/Workbridge/docs/TESTING.md)
- [Production Deployment Guide](file:///d:/Workbridge/docs/DEPLOYMENT.md)
- [Database & Indexing Guide](file:///d:/Workbridge/docs/DATABASE.md)
- [End-to-End User Guide](file:///d:/Workbridge/docs/USER_GUIDE.md)
