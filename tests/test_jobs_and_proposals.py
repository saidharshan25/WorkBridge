"""
tests/test_jobs_and_proposals.py — Automated Test Suite for WorkBridge Phase 3:
Jobs, Freelancer Proposals, Search/Filters, and Client Dashboard Management.
"""

from datetime import datetime, timezone, timedelta
import pytest
from bson import ObjectId
from pymongo import MongoClient
from werkzeug.security import generate_password_hash


@pytest.fixture
def client_app(monkeypatch):
    """Create test client with isolated MongoDB database."""
    import app as workbridge_app

    test_client = MongoClient("mongodb://127.0.0.1:27017/")
    test_db = test_client["workbridge_test_jobs_phase3"]

    # Clear all collections
    test_db["users"].delete_many({})
    test_db["freelancer_profiles"].delete_many({})
    test_db["messages"].delete_many({})
    test_db["jobs"].delete_many({})
    test_db["proposals"].delete_many({})

    # Ensure unique compound index on proposals
    test_db["proposals"].create_index([("job_id", 1), ("freelancer_id", 1)], unique=True)

    flask_app = workbridge_app.create_app()
    flask_app.config["TESTING"] = True
    flask_app.config["WTF_CSRF_ENABLED"] = False

    monkeypatch.setattr("database.mongodb._db", test_db)

    with flask_app.test_client() as client:
        yield client, test_db

    test_client.drop_database("workbridge_test_jobs_phase3")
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


# ===========================================================================
# 1. Job Creation and Management Tests
# ===========================================================================

def test_client_create_valid_job(client_app):
    """TEST: Client can create a valid job and it saves to MongoDB."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Tech Startup", "tech_client", "tech@client.com", "client")

    client.post("/login", data={"identifier": "tech_client", "password": "Password123"})

    job_data = {
        "title": "Build a Flask REST API with MongoDB",
        "category": "Web Development",
        "description": "We need an experienced Python developer to build clean REST API endpoints for our mobile application.",
        "required_skills": "Python, Flask, MongoDB, PyMongo",
        "budget_type": "fixed",
        "budget": "750.00",
        "deadline": (datetime.now().date() + timedelta(days=14)).isoformat(),
        "experience_level": "intermediate",
        "duration": "1-3 months",
    }

    res = client.post("/client/jobs/new", data=job_data, follow_redirects=True)
    assert res.status_code == 200

    job = test_db["jobs"].find_one({"title": "Build a Flask REST API with MongoDB"})
    assert job is not None
    assert str(job["client_id"]) == str(c_id)
    assert job["status"] == "open"
    assert job["budget"] == 750.0
    assert "Flask" in job["required_skills"]
    assert "Python" in job["required_skills"]


def test_invalid_job_data_rejected(client_app):
    """TEST: Invalid job inputs are rejected with validation error flashes."""
    client, test_db = client_app
    _create_user(test_db, "Tech Startup", "tech_client", "tech@client.com", "client")
    client.post("/login", data={"identifier": "tech_client", "password": "Password123"})

    # Short title & short description & negative budget
    bad_data = {
        "title": "API",
        "category": "",
        "description": "Too short",
        "required_skills": "",
        "budget_type": "fixed",
        "budget": "-50",
    }
    res = client.post("/client/jobs/new", data=bad_data, follow_redirects=True)
    assert b"Job title must be between 5 and 150 characters." in res.data
    assert test_db["jobs"].count_documents({}) == 0


def test_freelancer_blocked_from_creating_job(client_app):
    """TEST: Freelancer cannot access job creation route."""
    client, test_db = client_app
    _create_user(test_db, "Dev User", "dev_user", "dev@freelancer.com", "freelancer")
    client.post("/login", data={"identifier": "dev_user", "password": "Password123"})

    res = client.get("/client/jobs/new")
    assert res.status_code == 302
    assert "/freelancer/dashboard" in res.headers["Location"]


def test_unauthenticated_blocked_from_creating_job(client_app):
    """TEST: Logged-out visitor is redirected to /login."""
    client, _ = client_app
    res = client.get("/client/jobs/new")
    assert res.status_code == 302
    assert "/login" in res.headers["Location"]


def test_client_edit_own_job(client_app):
    """TEST: Client can edit their own job."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Client Alpha", "client_a", "ca@test.com", "client")
    client.post("/login", data={"identifier": "client_a", "password": "Password123"})

    job_id = test_db["jobs"].insert_one({
        "client_id": str(c_id),
        "client_name": "Client Alpha",
        "title": "Old Job Title For React Developer",
        "description": "Original long description with more than twenty characters for validation.",
        "category": "Web Development",
        "required_skills": ["React", "JavaScript"],
        "budget_type": "fixed",
        "budget": 300.0,
        "status": "open",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    edit_data = {
        "title": "Updated Job Title For Senior React",
        "description": "Updated long description that easily satisfies the minimum requirement.",
        "category": "Web Development",
        "required_skills": "React, TypeScript, Redux",
        "budget_type": "hourly",
        "budget": "65.00",
        "experience_level": "expert",
        "duration": "3-6 months",
    }
    res = client.post(f"/client/jobs/{job_id}/edit", data=edit_data, follow_redirects=True)
    assert res.status_code == 200

    updated = test_db["jobs"].find_one({"_id": job_id})
    assert updated["title"] == "Updated Job Title For Senior React"
    assert updated["budget"] == 65.0
    assert updated["budget_type"] == "hourly"
    assert "TypeScript" in updated["required_skills"]


def test_client_cannot_edit_other_clients_job(client_app):
    """TEST: Cross-client edit protection is strictly enforced server-side."""
    client, test_db = client_app
    owner_id = _create_user(test_db, "Owner Client", "owner_client", "owner@test.com", "client")
    _create_user(test_db, "Other Client", "other_client", "other@test.com", "client")

    job_id = test_db["jobs"].insert_one({
        "client_id": str(owner_id),
        "title": "Secret Project That Belongs To Owner",
        "description": "Description of owner project with plenty of text.",
        "category": "Web Development",
        "required_skills": ["Python"],
        "budget_type": "fixed",
        "budget": 500.0,
        "status": "open",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    # Log in as other client
    client.post("/login", data={"identifier": "other_client", "password": "Password123"})

    edit_data = {
        "title": "Hacked Title",
        "description": "Trying to modify owner's job without permission.",
        "category": "Web Development",
        "required_skills": "Python",
        "budget_type": "fixed",
        "budget": "100.00",
    }
    res = client.post(f"/client/jobs/{job_id}/edit", data=edit_data, follow_redirects=True)
    assert res.status_code == 200
    assert b"You can only edit your own job postings." in res.data

    # Verify document in DB was not changed
    db_job = test_db["jobs"].find_one({"_id": job_id})
    assert db_job["title"] == "Secret Project That Belongs To Owner"


def test_close_and_reopen_job(client_app):
    """TEST: Client can close and reopen their job."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Job Owner", "job_owner", "owner2@test.com", "client")
    client.post("/login", data={"identifier": "job_owner", "password": "Password123"})

    job_id = test_db["jobs"].insert_one({
        "client_id": str(c_id),
        "title": "3D Blender Animation for Product Launch",
        "description": "Looking for 3D artist to animate our wireless earphone product.",
        "category": "3D & Motion Design",
        "required_skills": ["Blender"],
        "budget_type": "fixed",
        "budget": 1200.0,
        "status": "open",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    # Close job
    res = client.post(f"/client/jobs/{job_id}/close", follow_redirects=True)
    assert res.status_code == 200
    assert test_db["jobs"].find_one({"_id": job_id})["status"] == "closed"

    # Reopen job
    res = client.post(f"/client/jobs/{job_id}/reopen", follow_redirects=True)
    assert res.status_code == 200
    assert test_db["jobs"].find_one({"_id": job_id})["status"] == "open"


# ===========================================================================
# 2. Public Job Discovery and Filter Tests
# ===========================================================================

def test_job_discovery_open_vs_closed(client_app):
    """TEST: Only open jobs appear on the public job board."""
    client, test_db = client_app
    jobs = test_db["jobs"]

    jobs.insert_one({
        "title": "Open Python Flask Microservice",
        "category": "Web Development",
        "description": "Full stack project for building microservices.",
        "required_skills": ["Python", "Flask"],
        "budget_type": "fixed",
        "budget": 800.0,
        "status": "open",
        "created_at": datetime.now(timezone.utc),
    })
    jobs.insert_one({
        "title": "Closed Legacy PHP Portal",
        "category": "Web Development",
        "description": "Legacy application that is now finished and closed.",
        "required_skills": ["PHP"],
        "budget_type": "fixed",
        "budget": 400.0,
        "status": "closed",
        "created_at": datetime.now(timezone.utc),
    })

    res = client.get("/jobs")
    assert res.status_code == 200
    assert b"Open Python Flask Microservice" in res.data
    assert b"Closed Legacy PHP Portal" not in res.data


def test_job_board_search_and_filters(client_app):
    """TEST: Keyword, category, budget range, and sort filters work."""
    client, test_db = client_app
    jobs = test_db["jobs"]

    jobs.insert_one({
        "title": "AI Image Generation Pipeline",
        "category": "AI & Machine Learning",
        "description": "Develop automated Stable Diffusion pipelines in PyTorch.",
        "required_skills": ["Python", "PyTorch", "AI"],
        "budget_type": "fixed",
        "budget": 2500.0,
        "status": "open",
        "created_at": datetime.now(timezone.utc) - timedelta(days=2),
    })
    jobs.insert_one({
        "title": "Minimal UI/UX Landing Page in Figma",
        "category": "UI/UX & Design",
        "description": "Design modern landing page mockups and design system tokens.",
        "required_skills": ["Figma", "UI/UX"],
        "budget_type": "hourly",
        "budget": 45.0,
        "status": "open",
        "created_at": datetime.now(timezone.utc) - timedelta(days=1),
    })

    # Search keyword
    res = client.get("/jobs?q=Stable+Diffusion")
    assert b"AI Image Generation Pipeline" in res.data
    assert b"Minimal UI/UX Landing Page" not in res.data

    # Category filter
    res = client.get("/jobs?category=UI/UX+%26+Design")
    assert b"Minimal UI/UX Landing Page" in res.data
    assert b"AI Image Generation Pipeline" not in res.data

    # Rate type filter
    res = client.get("/jobs?budget_type=hourly")
    assert b"Minimal UI/UX Landing Page" in res.data
    assert b"AI Image Generation Pipeline" not in res.data

    # Min budget
    res = client.get("/jobs?min_budget=1000")
    assert b"AI Image Generation Pipeline" in res.data
    assert b"Minimal UI/UX Landing Page" not in res.data


# ===========================================================================
# 3. Freelancer Proposal System Tests
# ===========================================================================

def test_freelancer_submit_proposal(client_app):
    """TEST: Freelancer can submit a valid proposal and job proposals_count increments."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Hiring Manager", "hirer", "hirer@test.com", "client")
    f_id = _create_user(test_db, "Talented Freelancer", "talent", "talent@test.com", "freelancer")

    job_id = test_db["jobs"].insert_one({
        "client_id": str(c_id),
        "client_name": "Hiring Manager",
        "title": "Build a SaaS Landing Page with Dark Mode",
        "category": "Web Development",
        "description": "Create a responsive landing page with custom CSS and interactive components.",
        "required_skills": ["HTML", "CSS", "JavaScript"],
        "budget_type": "fixed",
        "budget": 500.0,
        "status": "open",
        "proposals_count": 0,
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    # Login as freelancer
    client.post("/login", data={"identifier": "talent", "password": "Password123"})

    proposal_data = {
        "proposed_rate": "450.00",
        "delivery_timeline": "5 days",
        "cover_letter": "I have built over 15 responsive landing pages with vanilla CSS and rich animations. Here is my approach...",
    }
    res = client.post(f"/jobs/{job_id}/apply", data=proposal_data, follow_redirects=True)
    assert res.status_code == 200
    assert b"Your proposal was submitted successfully!" in res.data

    # Check MongoDB proposal record
    prop = test_db["proposals"].find_one({"job_id": str(job_id), "freelancer_id": str(f_id)})
    assert prop is not None
    assert prop["proposed_rate"] == 450.0
    assert prop["status"] == "pending"

    # Check job proposals_count incremented
    job = test_db["jobs"].find_one({"_id": job_id})
    assert job["proposals_count"] == 1


def test_duplicate_proposal_prevented(client_app):
    """TEST: Freelancer cannot apply twice to the same job."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Hiring Manager", "hirer", "hirer@test.com", "client")
    f_id = _create_user(test_db, "Talented Freelancer", "talent", "talent@test.com", "freelancer")

    job_id = test_db["jobs"].insert_one({
        "client_id": str(c_id),
        "title": "SEO Optimization Project",
        "category": "Marketing & SEO",
        "description": "Looking for technical SEO expert to audit our web application.",
        "required_skills": ["SEO"],
        "budget_type": "fixed",
        "budget": 300.0,
        "status": "open",
        "proposals_count": 0,
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    client.post("/login", data={"identifier": "talent", "password": "Password123"})

    proposal_data = {
        "proposed_rate": "300.00",
        "delivery_timeline": "3 days",
        "cover_letter": "This is my initial detailed cover letter with more than thirty chars.",
    }
    client.post(f"/jobs/{job_id}/apply", data=proposal_data, follow_redirects=True)

    # Second attempt
    res = client.post(f"/jobs/{job_id}/apply", data=proposal_data, follow_redirects=True)
    assert res.status_code == 200
    assert b"You have already" in res.data
    assert test_db["proposals"].count_documents({"job_id": str(job_id)}) == 1


def test_client_cannot_apply_to_jobs(client_app):
    """TEST: Client role is barred from submitting proposals."""
    client, test_db = client_app
    c1_id = _create_user(test_db, "Client One", "client_1", "c1@test.com", "client")
    _create_user(test_db, "Client Two", "client_2", "c2@test.com", "client")

    job_id = test_db["jobs"].insert_one({
        "client_id": str(c1_id),
        "title": "Graphic Design Overhaul",
        "category": "UI/UX & Design",
        "description": "Redesign corporate presentation decks and social banners.",
        "required_skills": ["Photoshop"],
        "budget_type": "fixed",
        "budget": 200.0,
        "status": "open",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    client.post("/login", data={"identifier": "client_2", "password": "Password123"})
    res = client.get(f"/jobs/{job_id}/apply", follow_redirects=True)
    assert b"Only freelancers can apply to jobs" in res.data


def test_cannot_apply_to_closed_job(client_app):
    """TEST: Closed jobs reject new proposals."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Client Boss", "boss", "boss@test.com", "client")
    _create_user(test_db, "Freelancer Joe", "joe", "joe@test.com", "freelancer")

    job_id = test_db["jobs"].insert_one({
        "client_id": str(c_id),
        "title": "Closed Mobile App",
        "category": "Mobile Development",
        "description": "Mobile application project that has been filled and closed.",
        "required_skills": ["Flutter"],
        "budget_type": "fixed",
        "budget": 1000.0,
        "status": "closed",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    client.post("/login", data={"identifier": "joe", "password": "Password123"})
    res = client.get(f"/jobs/{job_id}/apply", follow_redirects=True)
    assert b"This job is currently closed" in res.data


def test_freelancer_withdraw_proposal(client_app):
    """TEST: Freelancer can withdraw their own pending proposal."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Hirer", "hirer_w", "hirer_w@test.com", "client")
    f_id = _create_user(test_db, "Freelancer W", "free_w", "free_w@test.com", "freelancer")

    job_id = test_db["jobs"].insert_one({
        "client_id": str(c_id),
        "title": "Backend Architecture Review",
        "category": "Web Development",
        "description": "Review our database queries and indexing strategy in MongoDB.",
        "required_skills": ["MongoDB"],
        "budget_type": "fixed",
        "budget": 600.0,
        "status": "open",
        "proposals_count": 1,
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    prop_id = test_db["proposals"].insert_one({
        "job_id": str(job_id),
        "client_id": str(c_id),
        "freelancer_id": str(f_id),
        "proposed_rate": 550.0,
        "delivery_timeline": "4 days",
        "cover_letter": "I will review your queries and optimize compound indexes for you.",
        "status": "pending",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    client.post("/login", data={"identifier": "free_w", "password": "Password123"})
    res = client.post(f"/freelancer/proposals/{prop_id}/withdraw", follow_redirects=True)
    assert res.status_code == 200
    assert b"Your proposal has been withdrawn." in res.data

    updated_prop = test_db["proposals"].find_one({"_id": prop_id})
    assert updated_prop["status"] == "withdrawn"


# ===========================================================================
# 4. Client Applicant Management & Decisions Tests
# ===========================================================================

def test_client_view_and_accept_proposal(client_app):
    """
    TEST: Client can view applicants, accept winning proposal:
    - Selected proposal becomes 'accepted'
    - Competing pending proposal becomes 'rejected'
    - Job status transitions to 'closed'
    """
    client, test_db = client_app
    c_id = _create_user(test_db, "Big Client", "big_client", "big@test.com", "client")
    f1_id = _create_user(test_db, "Alice Dev", "alice_dev", "alice@test.com", "freelancer")
    f2_id = _create_user(test_db, "Bob Dev", "bob_dev", "bob@test.com", "freelancer")

    job_id = test_db["jobs"].insert_one({
        "client_id": str(c_id),
        "title": "Production E-Commerce Platform",
        "category": "Web Development",
        "description": "Complete online store with product catalog and checkout workflow.",
        "required_skills": ["Python", "Flask", "MongoDB"],
        "budget_type": "fixed",
        "budget": 2000.0,
        "status": "open",
        "proposals_count": 2,
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    # Alice proposal
    p_alice = test_db["proposals"].insert_one({
        "job_id": str(job_id),
        "client_id": str(c_id),
        "freelancer_id": str(f1_id),
        "freelancer_name": "Alice Dev",
        "proposed_rate": 1900.0,
        "delivery_timeline": "3 weeks",
        "cover_letter": "I have extensive e-commerce development experience with MongoDB.",
        "status": "pending",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    # Bob proposal (competing)
    p_bob = test_db["proposals"].insert_one({
        "job_id": str(job_id),
        "client_id": str(c_id),
        "freelancer_id": str(f2_id),
        "freelancer_name": "Bob Dev",
        "proposed_rate": 2000.0,
        "delivery_timeline": "4 weeks",
        "cover_letter": "I can build your e-commerce store with modern clean UI.",
        "status": "pending",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    # Log in as client
    client.post("/login", data={"identifier": "big_client", "password": "Password123"})

    # Check job applicants view loads
    res = client.get(f"/client/jobs/{job_id}/proposals")
    assert res.status_code == 200
    assert b"Alice Dev" in res.data
    assert b"Bob Dev" in res.data

    # Accept Alice's proposal
    res = client.post(f"/client/proposals/{p_alice}/accept", follow_redirects=True)
    assert res.status_code == 200
    assert b"accepted the proposal" in res.data

    # Verify Alice is accepted
    assert test_db["proposals"].find_one({"_id": p_alice})["status"] == "accepted"
    # Verify Bob was automatically rejected
    assert test_db["proposals"].find_one({"_id": p_bob})["status"] == "rejected"
    # Verify Job is closed
    assert test_db["jobs"].find_one({"_id": job_id})["status"] == "closed"


def test_cannot_accept_multiple_proposals_for_same_job(client_app):
    """TEST: Job cannot have multiple accepted proposals."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Corp Client", "corp_c", "corp@test.com", "client")
    f1_id = _create_user(test_db, "Dev 1", "dev_1", "d1@test.com", "freelancer")
    f2_id = _create_user(test_db, "Dev 2", "dev_2", "d2@test.com", "freelancer")

    job_id = test_db["jobs"].insert_one({
        "client_id": str(c_id),
        "title": "One Winner Project",
        "category": "Web Development",
        "description": "Project allowing only one accepted winner.",
        "required_skills": ["Python"],
        "budget_type": "fixed",
        "budget": 500.0,
        "status": "closed",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    p1 = test_db["proposals"].insert_one({
        "job_id": str(job_id),
        "client_id": str(c_id),
        "freelancer_id": str(f1_id),
        "status": "accepted",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    p2 = test_db["proposals"].insert_one({
        "job_id": str(job_id),
        "client_id": str(c_id),
        "freelancer_id": str(f2_id),
        "status": "pending",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    client.post("/login", data={"identifier": "corp_c", "password": "Password123"})
    res = client.post(f"/client/proposals/{p2}/accept", follow_redirects=True)
    assert b"already been accepted" in res.data


def test_client_reject_proposal(client_app):
    """TEST: Client can explicitly reject a pending proposal."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Company ABC", "abc_c", "abc@test.com", "client")
    f_id = _create_user(test_db, "Freelancer X", "free_x", "fx@test.com", "freelancer")

    job_id = test_db["jobs"].insert_one({
        "client_id": str(c_id),
        "title": "Copywriting Task",
        "category": "Content & Copywriting",
        "description": "Technical writing for developer documentation.",
        "required_skills": ["Documentation"],
        "budget_type": "fixed",
        "budget": 200.0,
        "status": "open",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    prop_id = test_db["proposals"].insert_one({
        "job_id": str(job_id),
        "client_id": str(c_id),
        "freelancer_id": str(f_id),
        "status": "pending",
        "created_at": datetime.now(timezone.utc),
    }).inserted_id

    client.post("/login", data={"identifier": "abc_c", "password": "Password123"})
    res = client.post(f"/client/proposals/{prop_id}/reject", follow_redirects=True)
    assert res.status_code == 200
    assert test_db["proposals"].find_one({"_id": prop_id})["status"] == "rejected"


def test_client_dashboard_metrics(client_app):
    """TEST: Client dashboard displays accurate job and proposal metrics."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Enterprise Client", "ent_client", "ent@test.com", "client")

    # Seed 2 open jobs, 1 closed job
    test_db["jobs"].insert_one({
        "client_id": str(c_id),
        "title": "Open Job 1",
        "status": "open",
        "budget": 100.0,
        "budget_type": "fixed",
        "category": "Web Development",
        "created_at": datetime.now(timezone.utc),
    })
    test_db["jobs"].insert_one({
        "client_id": str(c_id),
        "title": "Open Job 2",
        "status": "open",
        "budget": 200.0,
        "budget_type": "fixed",
        "category": "UI/UX & Design",
        "created_at": datetime.now(timezone.utc),
    })
    test_db["jobs"].insert_one({
        "client_id": str(c_id),
        "title": "Closed Job",
        "status": "closed",
        "budget": 300.0,
        "budget_type": "fixed",
        "category": "Marketing & SEO",
        "created_at": datetime.now(timezone.utc),
    })

    client.post("/login", data={"identifier": "ent_client", "password": "Password123"})
    res = client.get("/client/dashboard")
    assert res.status_code == 200
    # Check that counts appear
    assert b"Total Jobs" in res.data
    assert b"Open Jobs" in res.data
    assert b"Open Job 1" in res.data
    assert b"Open Job 2" in res.data
