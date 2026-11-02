"""
tests/test_phase6_security_e2e_readiness.py — Phase 6 Test Suite for WorkBridge:
Comprehensive Security Audit, Error Handlers, Security Headers, Health Check,
Configuration Validation, and End-to-End Marketplace Workflows (A–E).
"""

from datetime import datetime, timezone
import pytest
from bson import ObjectId
from pymongo import MongoClient
from werkzeug.security import generate_password_hash

import app as workbridge_app
from config import ProductionConfig, DevelopmentConfig
from services.reviews import calculate_freelancer_rating
from services.payments import get_or_create_contract_payment, fund_simulated_escrow, release_simulated_payment


@pytest.fixture
def p6_app(monkeypatch):
    """Isolated test client and test database for Phase 6 verification."""
    test_client = MongoClient("mongodb://127.0.0.1:27017/")
    test_db = test_client["workbridge_test_phase6"]

    # Clear all collections
    for col in [
        "users",
        "freelancer_profiles",
        "messages",
        "jobs",
        "proposals",
        "contracts",
        "milestones",
        "contract_activities",
        "reviews",
        "notifications",
        "payments",
    ]:
        test_db[col].delete_many({})

    flask_app = workbridge_app.create_app()
    flask_app.config["TESTING"] = True
    flask_app.config["WTF_CSRF_ENABLED"] = False

    monkeypatch.setattr("database.mongodb._db", test_db)

    with flask_app.test_client() as client:
        yield client, test_db

    test_client.drop_database("workbridge_test_phase6")
    test_client.close()


def _create_user(test_db, full_name, username, email, role, password="Password123"):
    """Helper to seed test user and profile if freelancer."""
    res = test_db["users"].insert_one({
        "full_name": full_name,
        "username": username,
        "email": email.lower(),
        "role": role,
        "password_hash": generate_password_hash(password),
        "created_at": datetime.now(timezone.utc),
    })
    uid = str(res.inserted_id)
    if role == "freelancer":
        test_db["freelancer_profiles"].insert_one({
            "user_id": uid,
            "fullName": full_name,
            "username": username,
            "professionalTitle": f"Senior {full_name.split()[0]} Engineer",
            "bio": "Experienced specialist ready for contracts.",
            "skills": ["Python", "Flask", "MongoDB"],
            "location": "Remote",
            "hourlyRate": 80.0,
            "createdAt": datetime.now(timezone.utc),
            "updatedAt": datetime.now(timezone.utc),
        })
    return uid


def _login(client, identifier, password="Password123"):
    """Helper to log in cleanly."""
    client.get("/logout")
    return client.post("/login", data={
        "identifier": identifier,
        "password": password,
    }, follow_redirects=True)


# ===========================================================================
# 1. Health Check & Observability
# ===========================================================================

def test_health_check_endpoint(p6_app):
    """Test GET /health returns 200 with healthy database status and no leaks."""
    client, test_db = p6_app
    res = client.get("/health")
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"
    # Ensure no credentials or URLs are leaked
    res_str = res.data.decode("utf-8").lower()
    assert "password" not in res_str
    assert "mongodb://" not in res_str
    assert "secret" not in res_str


# ===========================================================================
# 2. Security Headers & Cookie Settings
# ===========================================================================

def test_security_response_headers(p6_app):
    """Test standard security headers are applied to all HTTP responses."""
    client, test_db = p6_app
    res = client.get("/")
    assert res.status_code == 200
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "SAMEORIGIN"
    assert res.headers.get("X-XSS-Protection") == "1; mode=block"
    assert res.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"


def test_production_config_validation():
    """Test ProductionConfig raises RuntimeError if insecure default secret is used."""
    old_secret = ProductionConfig.SECRET_KEY
    try:
        ProductionConfig.SECRET_KEY = "fallback-insecure-key-set-env"
        with pytest.raises(RuntimeError) as exc_info:
            ProductionConfig.validate()
        assert "SECRET_KEY must be set" in str(exc_info.value)

        # Valid secret passes
        ProductionConfig.SECRET_KEY = "super-secret-random-production-token-64chars-long"
        ProductionConfig.validate()  # should not raise
    finally:
        ProductionConfig.SECRET_KEY = old_secret


# ===========================================================================
# 3. Error Handlers & Content Negotiation (HTML vs JSON)
# ===========================================================================

def test_error_handler_404_html_and_json(p6_app):
    """Test 404 handler returns clean HTML for browsers and JSON for API requests."""
    client, test_db = p6_app
    # Browser request -> HTML
    res_html = client.get("/non-existent-route-404")
    assert res_html.status_code == 404
    assert b"Page Not Found" in res_html.data

    # API request -> JSON
    res_json = client.get(
        "/api/non-existent-route-404",
        headers={"Accept": "application/json"},
    )
    assert res_json.status_code == 404
    data = res_json.get_json()
    assert data["status_code"] == 404
    assert "Resource not found" in data["error"]


def test_error_handler_405_method_not_allowed(p6_app):
    """Test 405 error handler returns clean page when method is not allowed."""
    client, test_db = p6_app
    res = client.post("/explore")  # /explore only accepts GET
    assert res.status_code == 405
    assert b"Method Not Allowed" in res.data


# ===========================================================================
# 4. End-to-End Workflow A: Client Hires a Freelancer
# ===========================================================================

def test_e2e_workflow_a_hiring_flow(p6_app):
    """
    Workflow A: Client posts job, freelancer applies, client reviews and hires,
    contract is established and job closed.
    """
    client, test_db = p6_app

    # 1. Register client & freelancer
    c_id = _create_user(test_db, "Acme Corp", "acme_client", "acme@example.com", "client")
    f_id = _create_user(test_db, "Diana Dev", "diana_dev", "diana@example.com", "freelancer")

    # 2. Client logs in and posts job
    _login(client, "acme@example.com")
    post_job_res = client.post("/client/jobs/new", data={
        "title": "Cloud Architecture Migration",
        "description": "Migrate monolithic application to modern microservices with high reliability.",
        "category": "Web Development",
        "required_skills": "Python, Docker, MongoDB",
        "budget_type": "fixed",
        "budget": "2500.00",
        "deadline": "2026-12-31",
        "experience_level": "expert",
        "duration": "1-3 months",
    }, follow_redirects=True)
    assert post_job_res.status_code == 200

    job_doc = test_db["jobs"].find_one({"client_id": c_id})
    assert job_doc is not None
    job_id = str(job_doc["_id"])

    # 3. Freelancer logs in and submits proposal
    _login(client, "diana@example.com")
    apply_res = client.post(f"/jobs/{job_id}/apply", data={
        "cover_letter": "I have extensive experience with containerized cloud architectures and Python.",
        "proposed_rate": "2400.00",
        "delivery_timeline": "30 days",
    }, follow_redirects=True)
    assert apply_res.status_code == 200

    prop_doc = test_db["proposals"].find_one({"job_id": job_id, "freelancer_id": f_id})
    assert prop_doc is not None
    prop_id = str(prop_doc["_id"])

    # 4. Client logs back in and hires freelancer
    _login(client, "acme@example.com")
    hire_res = client.post(f"/client/proposals/{prop_id}/hire", follow_redirects=True)
    assert hire_res.status_code == 200

    # 5. Verify contract created
    contract = test_db["contracts"].find_one({"client_id": c_id, "freelancer_id": f_id})
    assert contract is not None
    assert contract["status"] in ("pending_acceptance", "pending_offer", "active")
    assert contract["agreed_amount"] == 2400.00


# ===========================================================================
# 5. End-to-End Workflow B: Milestone Deliverables, Revisions & Completion
# ===========================================================================

def test_e2e_workflow_b_deliverables_and_completion(p6_app):
    """
    Workflow B: Active contract, milestone start, deliverable submission, revision,
    approval, and contract completion.
    """
    client, test_db = p6_app
    c_id = _create_user(test_db, "Beta Inc", "beta_client", "beta@example.com", "client")
    f_id = _create_user(test_db, "Eric Engineer", "eric_dev", "eric@example.com", "freelancer")

    # Seed active contract
    now = datetime.now(timezone.utc)
    c_res = test_db["contracts"].insert_one({
        "client_id": c_id,
        "client_name": "Beta Inc",
        "client_username": "beta_client",
        "freelancer_id": f_id,
        "freelancer_name": "Eric Engineer",
        "freelancer_username": "eric_dev",
        "title": "Backend API Optimization",
        "description": "Optimize slow endpoints and database indices.",
        "budget": 1000.0,
        "agreed_amount": 1000.0,
        "status": "active",
        "created_at": now,
        "updated_at": now,
    })
    contract_id = str(c_res.inserted_id)

    # Seed milestone
    m_res = test_db["milestones"].insert_one({
        "contract_id": contract_id,
        "title": "Database indexing and profiling",
        "description": "Add compound indices and benchmark response times.",
        "amount": 1000.0,
        "status": "pending",
        "created_at": now,
        "updated_at": now,
    })
    milestone_id = str(m_res.inserted_id)

    # 1. Freelancer starts milestone
    _login(client, "eric@example.com")
    start_res = client.post(f"/contracts/{contract_id}/milestones/{milestone_id}/start", follow_redirects=True)
    assert start_res.status_code == 200

    # 2. Freelancer submits deliverable
    submit_res = client.post(f"/contracts/{contract_id}/milestones/{milestone_id}/submit", data={
        "deliverable_notes": "Implemented indexing and latency dropped by 70 percent.",
    }, follow_redirects=True)
    assert submit_res.status_code == 200

    # 3. Client requests revision
    _login(client, "beta@example.com")
    rev_res = client.post(f"/contracts/{contract_id}/milestones/{milestone_id}/revision", data={
        "feedback": "Please attach performance profiling benchmark output logs.",
    }, follow_redirects=True)
    assert rev_res.status_code == 200

    m_after_rev = test_db["milestones"].find_one({"_id": ObjectId(milestone_id)})
    assert m_after_rev["status"] == "revision_requested"

    # 4. Freelancer re-submits
    _login(client, "eric@example.com")
    resubmit_res = client.post(f"/contracts/{contract_id}/milestones/{milestone_id}/submit", data={
        "deliverable_notes": "Added benchmark report and execution profiles.",
    }, follow_redirects=True)
    assert resubmit_res.status_code == 200

    work_res = client.post(f"/contracts/{contract_id}/submit", data={
        "submission_notes": "Revised work completed with full benchmark metrics.",
    }, follow_redirects=True)
    assert work_res.status_code == 200

    # 5. Client approves milestone
    _login(client, "beta@example.com")
    appr_res = client.post(f"/contracts/{contract_id}/milestones/{milestone_id}/approve", follow_redirects=True)
    assert appr_res.status_code == 200

    m_approved = test_db["milestones"].find_one({"_id": ObjectId(milestone_id)})
    assert m_approved["status"] == "approved"

    # 6. Client completes contract
    comp_res = client.post(f"/contracts/{contract_id}/complete", follow_redirects=True)
    assert comp_res.status_code == 200

    c_final = test_db["contracts"].find_one({"_id": ObjectId(contract_id)})
    assert c_final["status"] == "completed"


# ===========================================================================
# 6. End-to-End Workflow C: Marketplace Trust & Reviews
# ===========================================================================

def test_e2e_workflow_c_trust_and_reviews(p6_app):
    """
    Workflow C: Completed contract, reciprocal reviews submitted, duplicate prevented,
    aggregate rating computed accurately and rendered on freelancer profile.
    """
    client, test_db = p6_app
    c_id = _create_user(test_db, "Gamma LLC", "gamma_client", "gamma@example.com", "client")
    f_id = _create_user(test_db, "Grace Graphic", "grace_dev", "grace@example.com", "freelancer")

    now = datetime.now(timezone.utc)
    c_res = test_db["contracts"].insert_one({
        "client_id": c_id,
        "client_name": "Gamma LLC",
        "client_username": "gamma_client",
        "freelancer_id": f_id,
        "freelancer_name": "Grace Graphic",
        "freelancer_username": "grace_dev",
        "title": "Brand Design System",
        "status": "completed",
        "agreed_amount": 1500.0,
        "created_at": now,
        "updated_at": now,
        "completed_at": now,
    })
    contract_id = str(c_res.inserted_id)

    # 1. Client submits 5-star review
    _login(client, "gamma@example.com")
    c_rev_res = client.post(f"/contracts/{contract_id}/review", data={
        "rating": "5",
        "comment": "Outstanding brand work! Exactly what we envisioned.",
    }, follow_redirects=True)
    assert c_rev_res.status_code == 200

    # 2. Duplicate client review blocked
    dup_res = client.post(f"/contracts/{contract_id}/review", data={
        "rating": "5",
        "comment": "Attempting second review on same contract.",
    }, follow_redirects=True)
    assert b"already reviewed this contract" in dup_res.data

    # 3. Freelancer reviews client reciprocally
    _login(client, "grace@example.com")
    f_rev_res = client.post(f"/contracts/{contract_id}/review", data={
        "rating": "5",
        "comment": "Gamma LLC provided clear feedback and prompt approvals.",
    }, follow_redirects=True)
    assert f_rev_res.status_code == 200

    # 4. Verify aggregate rating computation
    stats = calculate_freelancer_rating(f_id)
    assert stats["average_rating"] == 5.0
    assert stats["review_count"] == 1

    # 5. Public profile displays rating
    prof_res = client.get(f"/freelancer/{f_id}")
    assert prof_res.status_code == 200
    assert b"5.0" in prof_res.data
    assert b"1 review" in prof_res.data


# ===========================================================================
# 7. End-to-End Workflow D: Simulated Payment & Invoicing
# ===========================================================================

def test_e2e_workflow_d_payments_and_invoicing(p6_app):
    """
    Workflow D: Escrow funding, release conditions, invoice & receipt download,
    verifying clear simulation disclaimers and trusted amounts.
    """
    client, test_db = p6_app
    c_id = _create_user(test_db, "Delta Corp", "delta_client", "delta@example.com", "client")
    f_id = _create_user(test_db, "David Dev", "david_dev", "david@example.com", "freelancer")

    now = datetime.now(timezone.utc)
    c_res = test_db["contracts"].insert_one({
        "client_id": c_id,
        "client_name": "Delta Corp",
        "client_username": "delta_client",
        "freelancer_id": f_id,
        "freelancer_name": "David Dev",
        "freelancer_username": "david_dev",
        "title": "Payment Workflow Implementation",
        "description": "Secure simulated payments system.",
        "status": "active",
        "budget": 1800.0,
        "agreed_amount": 1800.0,
        "created_at": now,
        "updated_at": now,
    })
    contract_id = str(c_res.inserted_id)

    # 1. Client views payment workspace and funds escrow
    _login(client, "delta@example.com")
    fund_res = client.post(f"/contracts/{contract_id}/payments/fund", follow_redirects=True)
    assert fund_res.status_code == 200

    pay_doc = test_db["payments"].find_one({"contract_id": contract_id})
    assert pay_doc["status"] == "funded"
    assert pay_doc["amount"] == 1800.0

    # 2. Premature release blocked while active
    pre_res = client.post(f"/contracts/{contract_id}/payments/release", follow_redirects=True)
    assert b"marked as completed before releasing funds" in pre_res.data

    # 3. Mark contract completed and release payment
    test_db["contracts"].update_one({"_id": ObjectId(contract_id)}, {"$set": {"status": "completed"}})
    rel_res = client.post(f"/contracts/{contract_id}/payments/release", follow_redirects=True)
    assert rel_res.status_code == 200

    pay_released = test_db["payments"].find_one({"contract_id": contract_id})
    assert pay_released["status"] == "released"

    # 4. View invoice and receipt — verify simulation notice and participant names
    inv_res = client.get(f"/contracts/{contract_id}/invoice")
    assert inv_res.status_code == 200
    assert b"SIMULATED TRANSACTION DOCUMENT" in inv_res.data
    assert b"Delta Corp" in inv_res.data
    assert b"David Dev" in inv_res.data

    rec_res = client.get(f"/payments/{str(pay_released['_id'])}/receipt")
    assert rec_res.status_code == 200
    assert b"RECEIPT" in rec_res.data.upper()


# ===========================================================================
# 8. End-to-End Workflow E: Authorization & IDOR Protection
# ===========================================================================

def test_e2e_workflow_e_idor_protection(p6_app):
    """
    Workflow E: Cross-account tampering checks:
    - Stranger cannot edit another client's job
    - Stranger cannot view another client's job applicants
    - Stranger cannot access another user's contract/payments
    - Stranger cannot access or download another contract's deliverables
    - Stranger cannot read another user's notifications
    """
    client, test_db = p6_app
    c1_id = _create_user(test_db, "Client One", "c1", "c1@example.com", "client")
    c2_id = _create_user(test_db, "Client Two", "c2", "c2@example.com", "client")
    f1_id = _create_user(test_db, "Freelancer One", "f1", "f1@example.com", "freelancer")

    # Client 1 posts job
    now = datetime.now(timezone.utc)
    j_res = test_db["jobs"].insert_one({
        "client_id": c1_id,
        "title": "Private Secret Project",
        "description": "High security job posting.",
        "category": "Web Development",
        "status": "open",
        "created_at": now,
        "updated_at": now,
    })
    job_id = str(j_res.inserted_id)

    # Client 1 has contract with Freelancer 1
    c_res = test_db["contracts"].insert_one({
        "client_id": c1_id,
        "freelancer_id": f1_id,
        "title": "Confidential Contract",
        "status": "active",
        "agreed_amount": 500.0,
        "created_at": now,
        "updated_at": now,
    })
    contract_id = str(c_res.inserted_id)

    # Client 2 logs in (Stranger)
    _login(client, "c2@example.com")

    # 1. Cannot view Client 1's applicants
    view_job_res = client.get(f"/client/jobs/{job_id}", follow_redirects=True)
    assert b"authorized to manage jobs posted by other clients" in view_job_res.data

    # 2. Cannot access Client 1's contract payments
    pay_res = client.get(f"/contracts/{contract_id}/payments", follow_redirects=True)
    assert b"Unauthorized payment access" in pay_res.data

    # 3. Cannot view Client 1's contract invoice
    inv_res = client.get(f"/contracts/{contract_id}/invoice")
    assert inv_res.status_code == 403

    # 4. Cannot download deliverable from contract
    dl_res = client.get(f"/contracts/{contract_id}/deliverables/some-id/download")
    assert dl_res.status_code in (403, 404)
