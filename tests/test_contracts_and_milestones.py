"""
tests/test_contracts_and_milestones.py — Automated Test Suite for WorkBridge Phase 4:
Contracts, Hiring, Project Milestones, Deliverable Submission & Activity Logs.
"""

import io
from datetime import datetime, timezone, timedelta
import pytest
from bson import ObjectId
from pymongo import MongoClient
from werkzeug.security import generate_password_hash


@pytest.fixture
def client_app(monkeypatch):
    """Create test client with isolated MongoDB database for Phase 4 tests."""
    import app as workbridge_app

    test_client = MongoClient("mongodb://127.0.0.1:27017/")
    test_db = test_client["workbridge_test_contracts_phase4"]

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
    ]:
        test_db[col].delete_many({})

    # Ensure indexes
    test_db["proposals"].create_index([("job_id", 1), ("freelancer_id", 1)], unique=True)
    test_db["contracts"].create_index([("client_id", 1), ("status", 1)])
    test_db["contracts"].create_index([("freelancer_id", 1), ("status", 1)])

    flask_app = workbridge_app.create_app()
    flask_app.config["TESTING"] = True
    flask_app.config["WTF_CSRF_ENABLED"] = False

    monkeypatch.setattr("database.mongodb._db", test_db)

    with flask_app.test_client() as client:
        yield client, test_db

    test_client.drop_database("workbridge_test_contracts_phase4")
    test_client.close()


def _create_user(test_db, full_name, username, email, role, password="Password123"):
    """Helper to seed test user."""
    return test_db["users"].insert_one({
        "full_name": full_name,
        "username": username,
        "email": email.lower(),
        "role": role,
        "password_hash": generate_password_hash(password),
        "created_at": datetime.now(timezone.utc),
    }).inserted_id


def _create_job(test_db, client_id, title="Build E-Commerce API", budget=800.0, status="open"):
    """Helper to seed a job."""
    return test_db["jobs"].insert_one({
        "client_id": str(client_id),
        "title": title,
        "category": "Web Development",
        "description": "Full-stack e-commerce project with milestone delivery.",
        "required_skills": ["Python", "Flask", "MongoDB"],
        "budget_type": "fixed",
        "budget": budget,
        "deadline": (datetime.now() + timedelta(days=20)).strftime("%Y-%m-%d"),
        "experience_level": "intermediate",
        "duration": "1 to 3 months",
        "status": status,
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
    }).inserted_id


def _create_proposal(test_db, job_id, client_id, freelancer_id, rate=750.0, status="pending"):
    """Helper to seed a proposal."""
    return test_db["proposals"].insert_one({
        "job_id": str(job_id),
        "client_id": str(client_id),
        "freelancer_id": str(freelancer_id),
        "proposed_rate": rate,
        "delivery_timeline": "14 days",
        "cover_letter": "I have deep expertise in building e-commerce platforms and can complete this smoothly.",
        "status": status,
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
    }).inserted_id


# ===========================================================================
# 1. Hiring Flow & Contract Creation Tests
# ===========================================================================

def test_client_hire_freelancer_success(client_app):
    """TEST: Client hires freelancer via POST /client/proposals/<id>/hire."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Alpha Corp", "alpha_client", "alpha@client.com", "client")
    f_id = _create_user(test_db, "Dev Jane", "jane_dev", "jane@freelance.com", "freelancer")
    f2_id = _create_user(test_db, "Dev Bob", "bob_dev", "bob@freelance.com", "freelancer")

    job_id = _create_job(test_db, c_id, title="Mobile App Backend", budget=1000.0)
    prop1_id = _create_proposal(test_db, job_id, c_id, f_id, rate=950.0)
    prop2_id = _create_proposal(test_db, job_id, c_id, f2_id, rate=1000.0)

    # Log in as client
    client.post("/login", data={"identifier": "alpha_client", "password": "Password123"})

    # Post hire request
    resp = client.post(f"/client/proposals/{prop1_id}/hire", follow_redirects=True)
    assert resp.status_code == 200

    # 1. Proposal 1 accepted, Proposal 2 auto-rejected
    p1 = test_db["proposals"].find_one({"_id": prop1_id})
    assert p1["status"] == "accepted"
    p2 = test_db["proposals"].find_one({"_id": prop2_id})
    assert p2["status"] == "rejected"

    # 2. Job marked closed
    job = test_db["jobs"].find_one({"_id": job_id})
    assert job["status"] == "closed"

    # 3. Contract created
    contract = test_db["contracts"].find_one({"job_id": str(job_id)})
    assert contract is not None
    assert contract["status"] == "pending_acceptance"
    assert contract["client_id"] == str(c_id)
    assert contract["freelancer_id"] == str(f_id)
    assert contract["budget"] == 950.0

    # 4. Milestone created
    milestone = test_db["milestones"].find_one({"contract_id": str(contract["_id"])})
    assert milestone is not None
    assert milestone["status"] == "pending"

    # 5. Activity logged
    act = test_db["contract_activities"].find_one({"contract_id": str(contract["_id"])})
    assert act is not None
    assert act["action"] == "contract_created"

    # 6. Notification message dispatched
    msg = test_db["messages"].find_one({"receiver_id": str(f_id), "sender_id": str(c_id)})
    msg_body = msg.get("body") or msg.get("message", "")
    assert "contract offer" in msg_body.lower()


def test_client_accept_proposal_backward_compatibility(client_app):
    """TEST: POST /client/proposals/<id>/accept works identically for backward compatibility."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Beta Corp", "beta_client", "beta@client.com", "client")
    f_id = _create_user(test_db, "Dev Mark", "mark_dev", "mark@freelance.com", "freelancer")

    job_id = _create_job(test_db, c_id, title="Frontend UI Redesign", budget=500.0)
    prop_id = _create_proposal(test_db, job_id, c_id, f_id, rate=500.0)

    client.post("/login", data={"identifier": "beta_client", "password": "Password123"})
    resp = client.post(f"/client/proposals/{prop_id}/accept", follow_redirects=True)
    assert resp.status_code == 200

    contract = test_db["contracts"].find_one({"job_id": str(job_id)})
    assert contract is not None
    assert contract["status"] == "pending_acceptance"


def test_unauthorized_hire_attempt(client_app):
    """TEST: Freelancer or unrelated client cannot hire."""
    client, test_db = client_app
    c1_id = _create_user(test_db, "Client 1", "c1_user", "c1@test.com", "client")
    c2_id = _create_user(test_db, "Client 2", "c2_user", "c2@test.com", "client")
    f_id = _create_user(test_db, "Dev Freelancer", "free_user", "f@test.com", "freelancer")

    job_id = _create_job(test_db, c1_id, title="Secret Project", budget=600.0)
    prop_id = _create_proposal(test_db, job_id, c1_id, f_id, rate=600.0)

    # 1. Freelancer trying to hire -> redirected or 403
    client.post("/login", data={"identifier": "free_user", "password": "Password123"})
    resp = client.post(f"/client/proposals/{prop_id}/hire")
    assert resp.status_code in [302, 403]
    client.get("/logout")

    # 2. Client 2 trying to hire Client 1's applicant -> redirected with error
    client.post("/login", data={"identifier": "c2_user", "password": "Password123"})
    resp = client.post(f"/client/proposals/{prop_id}/hire", follow_redirects=True)
    assert b"permission" in resp.data.lower() or b"not found" in resp.data.lower() or resp.status_code == 200
    assert test_db["contracts"].count_documents({"job_id": str(job_id)}) == 0


def test_duplicate_contract_prevention(client_app):
    """TEST: Cannot hire multiple freelancers or create duplicate contracts on the same job."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Gamma Client", "gamma_c", "gamma@test.com", "client")
    f1_id = _create_user(test_db, "Dev One", "dev1", "dev1@test.com", "freelancer")
    f2_id = _create_user(test_db, "Dev Two", "dev2", "dev2@test.com", "freelancer")

    job_id = _create_job(test_db, c_id, title="Single Dev Job", budget=400.0)
    prop1_id = _create_proposal(test_db, job_id, c_id, f1_id, rate=400.0)
    prop2_id = _create_proposal(test_db, job_id, c_id, f2_id, rate=400.0)

    client.post("/login", data={"identifier": "gamma_c", "password": "Password123"})

    # First hire succeeds
    client.post(f"/client/proposals/{prop1_id}/hire", follow_redirects=True)
    assert test_db["contracts"].count_documents({"job_id": str(job_id)}) == 1

    # Second hire on same job fails
    resp = client.post(f"/client/proposals/{prop2_id}/hire", follow_redirects=True)
    assert b"already exists" in resp.data.lower() or b"pending" in resp.data.lower() or b"active" in resp.data.lower()
    assert test_db["contracts"].count_documents({"job_id": str(job_id)}) == 1


# ===========================================================================
# 2. Contract Offer Acceptance & Decline (Freelancer)
# ===========================================================================

def test_freelancer_accept_and_decline_contract(client_app):
    """TEST: Freelancer can accept offer to activate contract, or decline to cancel."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Delta Corp", "delta_c", "delta@test.com", "client")
    f_id = _create_user(test_db, "Freelancer Grace", "grace_f", "grace@test.com", "freelancer")

    # Contract 1: Accept
    contract1_id = test_db["contracts"].insert_one({
        "client_id": str(c_id),
        "freelancer_id": str(f_id),
        "title": "Contract To Accept",
        "budget": 500.0,
        "status": "pending_acceptance",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    # Contract 2: Decline
    contract2_id = test_db["contracts"].insert_one({
        "client_id": str(c_id),
        "freelancer_id": str(f_id),
        "title": "Contract To Decline",
        "budget": 300.0,
        "status": "pending_acceptance",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    client.post("/login", data={"identifier": "grace_f", "password": "Password123"})

    # Accept Contract 1 -> active
    resp1 = client.post(f"/contracts/{contract1_id}/accept", follow_redirects=True)
    assert resp1.status_code == 200
    c1 = test_db["contracts"].find_one({"_id": contract1_id})
    assert c1["status"] == "active"

    # Decline Contract 2 -> cancelled
    resp2 = client.post(f"/contracts/{contract2_id}/decline", data={"reason": "Rate too low"}, follow_redirects=True)
    assert resp2.status_code == 200
    c2 = test_db["contracts"].find_one({"_id": contract2_id})
    assert c2["status"] == "cancelled"


def test_client_cannot_accept_contract_on_behalf_of_freelancer(client_app):
    """TEST: Only the hired freelancer can accept or decline a contract offer."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Client Solo", "client_solo", "solo@test.com", "client")
    f_id = _create_user(test_db, "Freelancer Solo", "free_solo", "solo_f@test.com", "freelancer")

    contract_id = test_db["contracts"].insert_one({
        "client_id": str(c_id),
        "freelancer_id": str(f_id),
        "title": "Solo Contract",
        "budget": 600.0,
        "status": "pending_acceptance",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    client.post("/login", data={"identifier": "client_solo", "password": "Password123"})
    resp = client.post(f"/contracts/{contract_id}/accept", follow_redirects=True)
    assert b"only the assigned freelancer" in resp.data.lower()
    c = test_db["contracts"].find_one({"_id": contract_id})
    assert c["status"] == "pending_acceptance"


# ===========================================================================
# 3. Contract Dashboard & Authorization
# ===========================================================================

def test_contracts_dashboard_access(client_app):
    """TEST: Authenticated users can view /contracts dashboard with proper metrics."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Dashboard Client", "dash_c", "dash@test.com", "client")
    f_id = _create_user(test_db, "Dashboard Dev", "dash_f", "dashf@test.com", "freelancer")

    test_db["contracts"].insert_one({
        "client_id": str(c_id),
        "freelancer_id": str(f_id),
        "title": "Active Web Project",
        "budget": 1200.0,
        "status": "active",
        "created_at": datetime.now(timezone.utc),
    })

    # Client view
    client.post("/login", data={"identifier": "dash_c", "password": "Password123"})
    resp = client.get("/contracts")
    assert resp.status_code == 200
    assert b"Active Web Project" in resp.data
    assert b"Contracts" in resp.data
    client.get("/logout")

    # Freelancer view
    client.post("/login", data={"identifier": "dash_f", "password": "Password123"})
    resp = client.get("/contracts")
    assert resp.status_code == 200
    assert b"Active Web Project" in resp.data


def test_contract_detail_unauthorized_access(client_app):
    """TEST: Unrelated user cannot view another user's contract detail."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Client Owner", "c_owner", "c_owner@test.com", "client")
    f_id = _create_user(test_db, "Freelancer Worker", "f_worker", "f_worker@test.com", "freelancer")
    stranger_id = _create_user(test_db, "Stranger Freelancer", "stranger", "stranger@test.com", "freelancer")

    contract_id = test_db["contracts"].insert_one({
        "client_id": str(c_id),
        "freelancer_id": str(f_id),
        "title": "Private Confidential Contract",
        "budget": 2000.0,
        "status": "active",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    # Stranger tries to view
    client.post("/login", data={"identifier": "stranger", "password": "Password123"})
    resp = client.get(f"/contracts/{contract_id}", follow_redirects=True)
    assert b"permission" in resp.data.lower() or b"unauthorized" in resp.data.lower() or resp.status_code == 403


# ===========================================================================
# 4. Milestone Management Tests
# ===========================================================================

def test_milestone_lifecycle(client_app):
    """TEST: Milestone creation -> start -> submission -> revision -> approval."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Milestone Client", "ms_client", "ms_client@test.com", "client")
    f_id = _create_user(test_db, "Milestone Freelancer", "ms_free", "ms_free@test.com", "freelancer")

    contract_id = test_db["contracts"].insert_one({
        "client_id": str(c_id),
        "freelancer_id": str(f_id),
        "title": "Milestone App Project",
        "budget": 1500.0,
        "status": "active",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    # 1. Client creates Milestone
    client.post("/login", data={"identifier": "ms_client", "password": "Password123"})
    resp = client.post(
        f"/contracts/{contract_id}/milestones/new",
        data={
            "title": "Sprint 1: Database Schema & Authentication",
            "description": "Set up MongoDB schemas, session management, and auth routes.",
            "amount": "500.00",
            "due_date": (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d"),
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    milestone = test_db["milestones"].find_one({"contract_id": str(contract_id), "title": "Sprint 1: Database Schema & Authentication"})
    assert milestone is not None
    assert milestone["status"] == "pending"
    assert milestone["amount"] == 500.0
    client.get("/logout")

    # 2. Freelancer starts milestone
    m_id = str(milestone["_id"])
    client.post("/login", data={"identifier": "ms_free", "password": "Password123"})
    resp = client.post(f"/contracts/{contract_id}/milestones/{m_id}/start", follow_redirects=True)
    assert resp.status_code == 200
    m = test_db["milestones"].find_one({"_id": ObjectId(m_id)})
    assert m["status"] == "in_progress"

    # 3. Freelancer submits milestone with note
    resp = client.post(
        f"/contracts/{contract_id}/milestones/{m_id}/submit",
        data={"submission_note": "Completed schemas and all unit tests pass with 100% coverage."},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    m = test_db["milestones"].find_one({"_id": ObjectId(m_id)})
    assert m["status"] == "submitted"
    assert m["submission_note"] == "Completed schemas and all unit tests pass with 100% coverage."
    client.get("/logout")

    # 4. Client requests revision
    client.post("/login", data={"identifier": "ms_client", "password": "Password123"})
    resp = client.post(
        f"/contracts/{contract_id}/milestones/{m_id}/revision",
        data={"feedback": "Please add password complexity checks."},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    m = test_db["milestones"].find_one({"_id": ObjectId(m_id)})
    assert m["status"] == "revision_requested"
    assert "feedback" in m and m["feedback"] == "Please add password complexity checks."
    client.get("/logout")

    # 5. Freelancer re-submits milestone
    client.post("/login", data={"identifier": "ms_free", "password": "Password123"})
    client.post(
        f"/contracts/{contract_id}/milestones/{m_id}/submit",
        data={"submission_note": "Added complexity regex and verified."},
        follow_redirects=True,
    )
    client.get("/logout")

    # 6. Client approves milestone
    client.post("/login", data={"identifier": "ms_client", "password": "Password123"})
    resp = client.post(f"/contracts/{contract_id}/milestones/{m_id}/approve", follow_redirects=True)
    assert resp.status_code == 200
    m = test_db["milestones"].find_one({"_id": ObjectId(m_id)})
    assert m["status"] == "approved"


def test_freelancer_cannot_create_or_approve_milestone(client_app):
    """TEST: Freelancer cannot create or approve milestones."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Milestone Boss", "ms_boss", "boss@test.com", "client")
    f_id = _create_user(test_db, "Milestone Sub", "ms_sub", "sub@test.com", "freelancer")

    contract_id = test_db["contracts"].insert_one({
        "client_id": str(c_id),
        "freelancer_id": str(f_id),
        "title": "Client Managed Project",
        "budget": 800.0,
        "status": "active",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    m_id = test_db["milestones"].insert_one({
        "contract_id": str(contract_id),
        "title": "Milestone A",
        "status": "submitted",
        "amount": 400.0,
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    client.post("/login", data={"identifier": "ms_sub", "password": "Password123"})

    # Try create milestone
    resp_create = client.post(
        f"/contracts/{contract_id}/milestones/new",
        data={"title": "Freelancer Added Milestone", "amount": "200.00"},
        follow_redirects=True,
    )
    assert b"only the client" in resp_create.data.lower()

    # Try approve milestone
    resp_approve = client.post(
        f"/contracts/{contract_id}/milestones/{m_id}/approve",
        follow_redirects=True,
    )
    assert b"only the client" in resp_approve.data.lower()
    m = test_db["milestones"].find_one({"_id": m_id})
    assert m["status"] == "submitted"


# ===========================================================================
# 5. Overall Project Submission & Completion Flow
# ===========================================================================

def test_contract_overall_submission_revision_and_completion(client_app):
    """TEST: Overall contract submission, revision request, and completion."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Project Client", "proj_c", "projc@test.com", "client")
    f_id = _create_user(test_db, "Project Freelancer", "proj_f", "projf@test.com", "freelancer")

    contract_id = test_db["contracts"].insert_one({
        "client_id": str(c_id),
        "freelancer_id": str(f_id),
        "title": "Full Web App Delivery",
        "budget": 2000.0,
        "status": "active",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    # 1. Freelancer submits overall project work -> work_submitted
    client.post("/login", data={"identifier": "proj_f", "password": "Password123"})
    resp = client.post(
        f"/contracts/{contract_id}/submit",
        data={"submission_note": "Final deliverables and documentation uploaded."},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    c = test_db["contracts"].find_one({"_id": contract_id})
    assert c["status"] == "work_submitted"
    assert c["submission_note"] == "Final deliverables and documentation uploaded."
    client.get("/logout")

    # 2. Client requests revision -> revision_requested
    client.post("/login", data={"identifier": "proj_c", "password": "Password123"})
    resp = client.post(
        f"/contracts/{contract_id}/revision",
        data={"feedback": "Need responsive fixes for mobile views."},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    c = test_db["contracts"].find_one({"_id": contract_id})
    assert c["status"] == "revision_requested"
    client.get("/logout")

    # 3. Freelancer resubmits work -> work_submitted
    client.post("/login", data={"identifier": "proj_f", "password": "Password123"})
    client.post(
        f"/contracts/{contract_id}/submit",
        data={"submission_note": "Mobile layout tested and resolved."},
        follow_redirects=True,
    )
    c = test_db["contracts"].find_one({"_id": contract_id})
    assert c["status"] == "work_submitted"
    client.get("/logout")

    # 4. Client completes contract -> completed
    client.post("/login", data={"identifier": "proj_c", "password": "Password123"})
    resp = client.post(f"/contracts/{contract_id}/complete", follow_redirects=True)
    assert resp.status_code == 200
    c = test_db["contracts"].find_one({"_id": contract_id})
    assert c["status"] == "completed"


def test_contract_completion_blocked_if_unapproved_milestones(client_app):
    """TEST: Contract cannot be completed if there are active unapproved milestones."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Strict Client", "strict_c", "strict@test.com", "client")
    f_id = _create_user(test_db, "Strict Freelancer", "strict_f", "strictf@test.com", "freelancer")

    contract_id = test_db["contracts"].insert_one({
        "client_id": str(c_id),
        "freelancer_id": str(f_id),
        "title": "Strict Milestone Contract",
        "budget": 1000.0,
        "status": "work_submitted",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    # Create unapproved milestone
    test_db["milestones"].insert_one({
        "contract_id": str(contract_id),
        "title": "Pending Milestone",
        "status": "in_progress",
        "amount": 500.0,
    })

    client.post("/login", data={"identifier": "strict_c", "password": "Password123"})
    resp = client.post(f"/contracts/{contract_id}/complete", follow_redirects=True)
    assert b"cannot be completed until all milestones" in resp.data.lower()
    c = test_db["contracts"].find_one({"_id": contract_id})
    assert c["status"] == "work_submitted"


# ===========================================================================
# 6. Deliverable Upload & Secure Download Tests
# ===========================================================================

def test_deliverable_file_upload_and_secure_download(client_app):
    """TEST: Freelancer uploads deliverable file; only contract participants can download."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Upload Client", "up_c", "upc@test.com", "client")
    f_id = _create_user(test_db, "Upload Freelancer", "up_f", "upf@test.com", "freelancer")
    stranger_id = _create_user(test_db, "Upload Stranger", "up_s", "ups@test.com", "freelancer")

    contract_id = test_db["contracts"].insert_one({
        "client_id": str(c_id),
        "freelancer_id": str(f_id),
        "title": "File Attachment Contract",
        "budget": 750.0,
        "status": "active",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    # Freelancer submits deliverable with file
    client.post("/login", data={"identifier": "up_f", "password": "Password123"})
    file_content = b"WorkBridge project delivery report content."
    file_obj = (io.BytesIO(file_content), "final_deliverable.pdf")

    resp = client.post(
        f"/contracts/{contract_id}/submit",
        data={
            "submission_note": "Here is the final PDF deliverable.",
            "deliverable_file": file_obj,
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert resp.status_code == 200

    c = test_db["contracts"].find_one({"_id": contract_id})
    assert len(c.get("deliverables", [])) > 0
    deliverable = c["deliverables"][0]
    deliverable_id = deliverable["id"]
    client.get("/logout")

    # 1. Client downloads deliverable -> success (200)
    client.post("/login", data={"identifier": "up_c", "password": "Password123"})
    dl_resp = client.get(f"/contracts/{contract_id}/deliverables/{deliverable_id}/download")
    assert dl_resp.status_code == 200
    assert dl_resp.data == file_content
    client.get("/logout")

    # 2. Freelancer downloads deliverable -> success (200)
    client.post("/login", data={"identifier": "up_f", "password": "Password123"})
    dl_resp = client.get(f"/contracts/{contract_id}/deliverables/{deliverable_id}/download")
    assert dl_resp.status_code == 200
    assert dl_resp.data == file_content
    client.get("/logout")

    # 3. Stranger tries to download -> blocked (403)
    client.post("/login", data={"identifier": "up_s", "password": "Password123"})
    dl_resp = client.get(f"/contracts/{contract_id}/deliverables/{deliverable_id}/download")
    assert dl_resp.status_code in [403, 302]


def test_deliverable_oversized_file_rejected_before_saving(client_app, monkeypatch):
    """TEST: Deliverable file exceeding MAX_DELIVERABLE_SIZE is rejected without saving to disk."""
    import io
    import os
    from werkzeug.datastructures import FileStorage
    from routes.contracts import _get_file_size, _get_deliverables_dir

    client, test_db = client_app

    # Test _get_file_size helper
    dummy_data = b"x" * 2048
    fs = FileStorage(stream=io.BytesIO(dummy_data), filename="test.pdf")
    assert _get_file_size(fs) == 2048
    # Ensure stream position was reset to 0
    assert fs.read() == dummy_data

    # Setup contract
    c_id = _create_user(test_db, "Over Client", "over_c", "over_c@test.com", "client")
    f_id = _create_user(test_db, "Over Free", "over_f", "over_f@test.com", "freelancer")

    contract_id = test_db["contracts"].insert_one({
        "client_id": str(c_id),
        "freelancer_id": str(f_id),
        "title": "Size Test Contract",
        "budget": 500.0,
        "status": "active",
        "deliverables": [],
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    # Temporarily lower MAX_DELIVERABLE_SIZE to 500 bytes for test efficiency
    monkeypatch.setattr("routes.contracts.MAX_DELIVERABLE_SIZE", 500)

    # Count files in deliverables dir before attempt
    with client.application.app_context():
        storage_dir = _get_deliverables_dir()
    files_before = set(os.listdir(storage_dir)) if os.path.exists(storage_dir) else set()

    # Log in as freelancer and submit 1000-byte file (exceeds 500)
    client.post("/login", data={"identifier": "over_f", "password": "Password123"})
    large_content = b"A" * 1000
    resp = client.post(
        f"/contracts/{contract_id}/submit",
        data={
            "submission_notes": "Attempting oversized submission",
            "deliverable_file": (io.BytesIO(large_content), "large_deliverable.pdf"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"File size exceeds 15 MB limit." in resp.data

    # Verify NO new file was saved to storage dir
    files_after = set(os.listdir(storage_dir)) if os.path.exists(storage_dir) else set()
    assert files_after == files_before

    # Verify contract document has zero deliverables
    c = test_db["contracts"].find_one({"_id": contract_id})
    assert len(c.get("deliverables", [])) == 0
