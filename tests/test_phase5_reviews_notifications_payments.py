"""
tests/test_phase5_reviews_notifications_payments.py — Phase 5 Test Suite for WorkBridge:
Ratings and Reviews, In-App Notifications, Simulated Escrow & Payments, Invoicing, and Real-Time Messaging.
"""

from datetime import datetime, timezone
import pytest
from bson import ObjectId
from pymongo import MongoClient
from werkzeug.security import generate_password_hash

from services.reviews import calculate_freelancer_rating
from services.notifications import create_notification, get_unread_notifications_count
from services.payments import get_or_create_contract_payment, fund_simulated_escrow, release_simulated_payment, refund_simulated_payment


@pytest.fixture
def client_app(monkeypatch):
    """Create test client with isolated MongoDB database for Phase 5 tests."""
    import app as workbridge_app

    test_client = MongoClient("mongodb://127.0.0.1:27017/")
    test_db = test_client["workbridge_test_phase5"]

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

    # Ensure indexes
    test_db["reviews"].create_index([("contract_id", 1), ("reviewer_id", 1)], unique=True)
    test_db["notifications"].create_index([("user_id", 1), ("is_read", 1), ("created_at", -1)])
    test_db["payments"].create_index([("payment_reference", 1)], unique=True)

    flask_app = workbridge_app.create_app()
    flask_app.config["TESTING"] = True
    flask_app.config["WTF_CSRF_ENABLED"] = False

    monkeypatch.setattr("database.mongodb._db", test_db)

    with flask_app.test_client() as client:
        yield client, test_db

    test_client.drop_database("workbridge_test_phase5")
    test_client.close()


def _create_user(test_db, full_name, username, email, role, password="Password123"):
    """Helper to seed test user."""
    res = test_db["users"].insert_one({
        "full_name": full_name,
        "username": username,
        "email": email.lower(),
        "role": role,
        "password_hash": generate_password_hash(password),
        "created_at": datetime.now(timezone.utc),
    })
    if role == "freelancer":
        test_db["freelancer_profiles"].insert_one({
            "user_id": str(res.inserted_id),
            "fullName": full_name,
            "username": username,
            "professionalTitle": f"Expert {full_name.split()[0]}",
            "bio": f"Experienced {role} ready to work.",
            "skills": ["Python", "Flask", "MongoDB"],
            "location": "Remote",
            "hourlyRate": 65.0,
            "createdAt": datetime.now(timezone.utc),
            "updatedAt": datetime.now(timezone.utc),
        })
    return str(res.inserted_id)


def _login(client, email_or_username, password="Password123"):
    """Helper to log in."""
    client.get("/logout")
    return client.post("/login", data={
        "identifier": email_or_username,
        "password": password,
    }, follow_redirects=True)


def _create_contract(test_db, client_id, freelancer_id, status="completed", amount=750.0):
    """Helper to create a contract with an initial milestone."""
    now = datetime.now(timezone.utc)
    c_user = test_db["users"].find_one({"_id": ObjectId(client_id) if ObjectId.is_valid(client_id) else client_id})
    f_user = test_db["users"].find_one({"_id": ObjectId(freelancer_id) if ObjectId.is_valid(freelancer_id) else freelancer_id})
    client_name = (c_user.get("full_name") if c_user else None) or "Test Client"
    client_username = (c_user.get("username") if c_user else None) or "testclient"
    freelancer_name = (f_user.get("full_name") if f_user else None) or "Test Freelancer"
    freelancer_username = (f_user.get("username") if f_user else None) or "testfreelancer"

    c_res = test_db["contracts"].insert_one({
        "client_id": str(client_id),
        "client_name": client_name,
        "client_username": client_username,
        "freelancer_id": str(freelancer_id),
        "freelancer_name": freelancer_name,
        "freelancer_username": freelancer_username,
        "title": "Full-Stack Web App Development",
        "description": "Develop modern web app with clean architecture.",
        "budget": float(amount),
        "agreed_amount": float(amount),
        "budget_type": "fixed",
        "status": status,
        "created_at": now,
        "updated_at": now,
        "completed_at": now if status == "completed" else None,
    })
    c_id = str(c_res.inserted_id)
    test_db["milestones"].insert_one({
        "contract_id": c_id,
        "title": "Milestone 1: Core Features",
        "amount": float(amount),
        "status": "approved" if status == "completed" else "pending",
        "created_at": now,
        "updated_at": now,
    })
    return c_id


# ===========================================================================
# 1. Ratings and Reviews Tests
# ===========================================================================

def test_review_submission_success_and_ratings(client_app):
    """Test client can review freelancer after contract is completed."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Alice Client", "alice", "alice@example.com", "client")
    f_id = _create_user(test_db, "Bob Freelancer", "bob", "bob@example.com", "freelancer")

    contract_id = _create_contract(test_db, c_id, f_id, status="completed", amount=800.0)

    # Log in as client
    _login(client, "alice@example.com")

    # Access review form
    form_res = client.get(f"/contracts/{contract_id}/review")
    assert form_res.status_code == 200
    assert b"Rate &amp; Review Bob Freelancer" in form_res.data or b"Rate & Review Bob Freelancer" in form_res.data

    # Submit valid 5-star review
    post_res = client.post(f"/contracts/{contract_id}/review", data={
        "rating": "5",
        "comment": "Outstanding work! High code quality, prompt delivery, and great communication.",
    }, follow_redirects=True)
    assert post_res.status_code == 200

    # Verify review in database
    rev = test_db["reviews"].find_one({"contract_id": contract_id, "reviewer_id": c_id})
    assert rev is not None
    assert rev["rating"] == 5
    assert rev["reviewee_id"] == f_id

    # Verify aggregate calculation
    stats = calculate_freelancer_rating(f_id)
    assert stats["average_rating"] == 5.0
    assert stats["review_count"] == 1
    assert len(stats["reviews"]) == 1

    # Verify notification created for freelancer
    notif = test_db["notifications"].find_one({"user_id": f_id, "type": "review_received"})
    assert notif is not None
    assert "5" in notif["title"]


def test_reciprocal_reviews_freelancer_reviews_client(client_app):
    """Test freelancer can also leave review for client on completed contract."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Alice Client", "alice", "alice@example.com", "client")
    f_id = _create_user(test_db, "Bob Freelancer", "bob", "bob@example.com", "freelancer")

    contract_id = _create_contract(test_db, c_id, f_id, status="completed", amount=500.0)

    _login(client, "bob@example.com")
    post_res = client.post(f"/contracts/{contract_id}/review", data={
        "rating": "5",
        "comment": "Alice was fantastic to work with. Very clear project guidelines.",
    }, follow_redirects=True)
    assert post_res.status_code == 200

    rev = test_db["reviews"].find_one({"contract_id": contract_id, "reviewer_id": f_id})
    assert rev is not None
    assert rev["reviewee_id"] == c_id
    assert rev["rating"] == 5


def test_review_validation_ratings_and_comments(client_app):
    """Test invalid ratings (<1, >5, non-int) and comments (<10 chars) are rejected."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Alice Client", "alice", "alice@example.com", "client")
    f_id = _create_user(test_db, "Bob Freelancer", "bob", "bob@example.com", "freelancer")

    contract_id = _create_contract(test_db, c_id, f_id, status="completed")
    _login(client, "alice@example.com")

    # Invalid rating > 5
    res1 = client.post(f"/contracts/{contract_id}/review", data={
        "rating": "6",
        "comment": "Valid length comment here for testing.",
    }, follow_redirects=True)
    assert b"Rating must be an integer between 1 and 5" in res1.data

    # Invalid rating < 1
    res2 = client.post(f"/contracts/{contract_id}/review", data={
        "rating": "0",
        "comment": "Valid length comment here for testing.",
    }, follow_redirects=True)
    assert b"Rating must be an integer between 1 and 5" in res2.data

    # Short comment < 10 characters
    res3 = client.post(f"/contracts/{contract_id}/review", data={
        "rating": "4",
        "comment": "Good",
    }, follow_redirects=True)
    assert b"at least 10 characters" in res3.data


def test_review_eligibility_incomplete_contract_prevented(client_app):
    """Test reviewing an active or uncompleted contract is blocked."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Alice Client", "alice", "alice@example.com", "client")
    f_id = _create_user(test_db, "Bob Freelancer", "bob", "bob@example.com", "freelancer")

    # Contract status is 'active', not 'completed'
    contract_id = _create_contract(test_db, c_id, f_id, status="active")
    _login(client, "alice@example.com")

    res = client.post(f"/contracts/{contract_id}/review", data={
        "rating": "5",
        "comment": "Cannot review yet because active.",
    }, follow_redirects=True)
    assert b"Reviews can only be submitted for completed contracts" in res.data
    assert test_db["reviews"].count_documents({}) == 0


def test_review_duplicate_and_self_review_prevention(client_app):
    """Test duplicate review on same contract by same reviewer is prevented."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Alice Client", "alice", "alice@example.com", "client")
    f_id = _create_user(test_db, "Bob Freelancer", "bob", "bob@example.com", "freelancer")

    contract_id = _create_contract(test_db, c_id, f_id, status="completed")
    _login(client, "alice@example.com")

    # First review succeeds
    client.post(f"/contracts/{contract_id}/review", data={
        "rating": "5",
        "comment": "First review with great feedback.",
    }, follow_redirects=True)
    assert test_db["reviews"].count_documents({}) == 1

    # Second review attempt fails
    dup_res = client.post(f"/contracts/{contract_id}/review", data={
        "rating": "4",
        "comment": "Attempting second review on same contract.",
    }, follow_redirects=True)
    assert b"already reviewed this contract" in dup_res.data
    assert test_db["reviews"].count_documents({}) == 1


def test_review_unauthorized_user_blocked(client_app):
    """Test non-participant cannot review contract."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Alice Client", "alice", "alice@example.com", "client")
    f_id = _create_user(test_db, "Bob Freelancer", "bob", "bob@example.com", "freelancer")
    stranger_id = _create_user(test_db, "Stranger", "stranger", "stranger@example.com", "client")

    contract_id = _create_contract(test_db, c_id, f_id, status="completed")
    _login(client, "stranger@example.com")

    res = client.post(f"/contracts/{contract_id}/review", data={
        "rating": "5",
        "comment": "I am not part of this contract.",
    }, follow_redirects=True)
    assert b"Only participants of this contract can submit reviews" in res.data
    assert test_db["reviews"].count_documents({}) == 0


def test_aggregate_ratings_calculation(client_app):
    """Test calculate_freelancer_rating handles multiple ratings and empty states accurately."""
    client, test_db = client_app
    f_id = _create_user(test_db, "Carol Coder", "carol", "carol@example.com", "freelancer")

    # Empty state
    empty_stats = calculate_freelancer_rating(f_id)
    assert empty_stats["average_rating"] == 0.0
    assert empty_stats["review_count"] == 0
    assert empty_stats["reviews"] == []

    # Insert two reviews: 5 and 4 stars
    now = datetime.now(timezone.utc)
    test_db["reviews"].insert_one({
        "contract_id": "c1",
        "reviewer_id": "u1",
        "reviewee_id": f_id,
        "rating": 5,
        "comment": "Perfect work",
        "created_at": now,
    })
    test_db["reviews"].insert_one({
        "contract_id": "c2",
        "reviewer_id": "u2",
        "reviewee_id": f_id,
        "rating": 4,
        "comment": "Good job overall",
        "created_at": now,
    })

    stats = calculate_freelancer_rating(f_id)
    assert stats["average_rating"] == 4.5
    assert stats["review_count"] == 2


# ===========================================================================
# 2. In-App Notification Center Tests
# ===========================================================================

def test_notification_unread_count_and_list(client_app):
    """Test notification list endpoint and unread count JSON API."""
    client, test_db = client_app
    u_id = _create_user(test_db, "Dave User", "dave", "dave@example.com", "freelancer")

    # Add 2 notifications
    create_notification(
        user_id=u_id,
        notification_type="proposal_received",
        title="Test Notice 1",
        message="Message 1 content",
    )
    create_notification(
        user_id=u_id,
        notification_type="contract_offer",
        title="Test Notice 2",
        message="Message 2 content",
    )

    _login(client, "dave@example.com")

    # Check unread count API
    api_res = client.get("/api/notifications/unread-count")
    assert api_res.status_code == 200
    json_data = api_res.get_json()
    assert json_data["unread_count"] == 2

    # Check notifications center view
    view_res = client.get("/notifications")
    assert view_res.status_code == 200
    assert b"Notifications" in view_res.data
    assert b"Test Notice 1" in view_res.data
    assert b"Test Notice 2" in view_res.data


def test_notification_mark_read_and_read_all(client_app):
    """Test marking individual notification and mark all as read."""
    client, test_db = client_app
    u_id = _create_user(test_db, "Dave User", "dave", "dave@example.com", "freelancer")

    n1_id = create_notification(user_id=u_id, title="Notice 1", message="Body 1")
    n2_id = create_notification(user_id=u_id, title="Notice 2", message="Body 2")

    _login(client, "dave@example.com")

    # Mark single notification as read
    client.post(f"/notifications/{n1_id}/read", follow_redirects=True)
    doc1 = test_db["notifications"].find_one({"_id": ObjectId(n1_id)})
    doc2 = test_db["notifications"].find_one({"_id": ObjectId(n2_id)})
    assert doc1["is_read"] is True
    assert doc2["is_read"] is False

    # Mark all as read
    client.post("/notifications/read-all", follow_redirects=True)
    doc2_updated = test_db["notifications"].find_one({"_id": ObjectId(n2_id)})
    assert doc2_updated["is_read"] is True

    # Count is now 0
    assert get_unread_notifications_count(u_id) == 0


def test_notification_isolation_cannot_access_others(client_app):
    """Test user A cannot mark as read or access user B's notifications."""
    client, test_db = client_app
    user_a = _create_user(test_db, "User A", "usera", "a@example.com", "client")
    user_b = _create_user(test_db, "User B", "userb", "b@example.com", "freelancer")

    n_b_id = create_notification(user_id=user_b, title="B Secret", message="Private B")

    # Log in as User A
    _login(client, "a@example.com")

    # Attempt to mark User B's notification as read
    res = client.post(f"/notifications/{n_b_id}/read")
    # Verify User B's notification is still unread in database
    doc = test_db["notifications"].find_one({"_id": ObjectId(n_b_id)})
    assert doc["is_read"] is False

    # Notification center for A does not display B's notice
    a_center = client.get("/notifications")
    assert b"B Secret" not in a_center.data


# ===========================================================================
# 3. Simulated Escrow and Payments Tests
# ===========================================================================

def test_simulated_payment_lifecycle_fund_and_release(client_app):
    """Test complete simulated payment lifecycle: fund escrow -> complete contract -> release payment."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Client Chris", "chris", "chris@example.com", "client")
    f_id = _create_user(test_db, "Freelancer Fran", "fran", "fran@example.com", "freelancer")

    contract_id = _create_contract(test_db, c_id, f_id, status="active", amount=1200.0)

    # Log in as client
    _login(client, "chris@example.com")

    # 1. Access payments page
    pay_res = client.get(f"/contracts/{contract_id}/payments")
    assert pay_res.status_code == 200
    assert b"Escrow &amp; Payment Workspace" in pay_res.data or b"Escrow" in pay_res.data
    assert b"1200.00" in pay_res.data
    assert b"Pending Client Funding" in pay_res.data

    # 2. Fund simulated escrow
    fund_res = client.post(f"/contracts/{contract_id}/payments/fund", follow_redirects=True)
    assert fund_res.status_code == 200
    assert b"funded" in fund_res.data.lower()

    # Check payment document in MongoDB
    pay_doc = test_db["payments"].find_one({"contract_id": contract_id})
    assert pay_doc["status"] == "funded"
    assert pay_doc["amount"] == 1200.0
    assert pay_doc["funded_at"] is not None

    # Check audit trail
    assert len(pay_doc["audit_trail"]) >= 2  # created and funded
    assert any(a["action"] == "escrow_funded" for a in pay_doc["audit_trail"])

    # 3. Premature release blocked while contract is active
    premature_res = client.post(f"/contracts/{contract_id}/payments/release", follow_redirects=True)
    assert b"marked as completed before releasing funds" in premature_res.data
    pay_doc_after = test_db["payments"].find_one({"contract_id": contract_id})
    assert pay_doc_after["status"] == "funded"

    # 4. Mark contract as completed
    test_db["contracts"].update_one({"_id": ObjectId(contract_id)}, {"$set": {"status": "completed"}})

    # 5. Release payment
    release_res = client.post(f"/contracts/{contract_id}/payments/release", follow_redirects=True)
    assert release_res.status_code == 200
    assert b"released" in release_res.data.lower()

    pay_doc_released = test_db["payments"].find_one({"contract_id": contract_id})
    assert pay_doc_released["status"] == "released"
    assert pay_doc_released["released_at"] is not None
    assert any(a["action"] == "payment_released" for a in pay_doc_released["audit_trail"])


def test_simulated_payment_refund_on_cancellation(client_app):
    """Test simulated refund when contract is cancelled."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Client Chris", "chris", "chris@example.com", "client")
    f_id = _create_user(test_db, "Freelancer Fran", "fran", "fran@example.com", "freelancer")

    contract_id = _create_contract(test_db, c_id, f_id, status="active", amount=600.0)

    # Fund escrow
    contract = test_db["contracts"].find_one({"_id": ObjectId(contract_id)})
    fund_simulated_escrow(contract, c_id)

    # Cancel contract
    test_db["contracts"].update_one({"_id": ObjectId(contract_id)}, {"$set": {"status": "cancelled"}})

    _login(client, "chris@example.com")
    refund_res = client.post(f"/contracts/{contract_id}/payments/refund", data={
        "reason": "Mutual project cancellation",
    }, follow_redirects=True)
    assert refund_res.status_code == 200

    pay_doc = test_db["payments"].find_one({"contract_id": contract_id})
    assert pay_doc["status"] == "refunded"
    assert pay_doc["refunded_at"] is not None


def test_simulated_payment_unauthorized_access_prevented(client_app):
    """Test stranger cannot access or trigger payment actions on another user's contract."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Client Chris", "chris", "chris@example.com", "client")
    f_id = _create_user(test_db, "Freelancer Fran", "fran", "fran@example.com", "freelancer")
    stranger_id = _create_user(test_db, "Stranger Sam", "sam", "sam@example.com", "client")

    contract_id = _create_contract(test_db, c_id, f_id, status="active", amount=500.0)

    _login(client, "sam@example.com")

    # Unauthorized view
    get_res = client.get(f"/contracts/{contract_id}/payments", follow_redirects=True)
    assert b"Unauthorized payment access" in get_res.data

    # Unauthorized fund action
    fund_res = client.post(f"/contracts/{contract_id}/payments/fund", follow_redirects=True)
    assert b"Only the client on this contract can fund escrow" in fund_res.data


# ===========================================================================
# 4. Invoice and Receipt Generation Tests
# ===========================================================================

def test_invoice_content_and_simulation_disclaimer(client_app):
    """Test invoice contains WorkBridge branding, participants, amount, and simulation notices."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Alice Client", "alice", "alice@example.com", "client")
    f_id = _create_user(test_db, "Bob Freelancer", "bob", "bob@example.com", "freelancer")

    contract_id = _create_contract(test_db, c_id, f_id, status="active", amount=950.0)

    _login(client, "alice@example.com")
    inv_res = client.get(f"/contracts/{contract_id}/invoice")
    assert inv_res.status_code == 200
    assert b"WorkBridge" in inv_res.data
    assert b"INVOICE" in inv_res.data.upper()
    assert b"SIMULATED TRANSACTION DOCUMENT" in inv_res.data
    assert b"Alice Client" in inv_res.data
    assert b"Bob Freelancer" in inv_res.data
    assert b"950.00" in inv_res.data


def test_invoice_unauthorized_blocked(client_app):
    """Test non-participant cannot view contract invoice."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Alice Client", "alice", "alice@example.com", "client")
    f_id = _create_user(test_db, "Bob Freelancer", "bob", "bob@example.com", "freelancer")
    stranger_id = _create_user(test_db, "Stranger", "stranger", "stranger@example.com", "client")

    contract_id = _create_contract(test_db, c_id, f_id, status="active")

    _login(client, "stranger@example.com")
    res = client.get(f"/contracts/{contract_id}/invoice")
    assert res.status_code == 403


def test_payment_receipt_generation(client_app):
    """Test receipt generation for released payment record."""
    client, test_db = client_app
    c_id = _create_user(test_db, "Alice Client", "alice", "alice@example.com", "client")
    f_id = _create_user(test_db, "Bob Freelancer", "bob", "bob@example.com", "freelancer")

    contract_id = _create_contract(test_db, c_id, f_id, status="completed", amount=500.0)
    contract = test_db["contracts"].find_one({"_id": ObjectId(contract_id)})
    fund_simulated_escrow(contract, c_id)
    release_simulated_payment(contract, c_id)

    pay_doc = test_db["payments"].find_one({"contract_id": contract_id})
    payment_id = str(pay_doc["_id"])

    _login(client, "bob@example.com")
    rec_res = client.get(f"/payments/{payment_id}/receipt")
    assert rec_res.status_code == 200
    assert b"RECEIPT" in rec_res.data.upper()
    assert b"REC-WB-" in rec_res.data
    assert b"500.00" in rec_res.data
    assert b"SIMULATED TRANSACTION DOCUMENT" in rec_res.data


# ===========================================================================
# 5. Real-Time Messaging Updates Tests
# ===========================================================================

def test_messaging_ajax_send_and_polling(client_app):
    """Test sending messages via AJAX and polling updates with conversation isolation."""
    client, test_db = client_app
    u1_id = _create_user(test_db, "User One", "userone", "one@example.com", "client")
    u2_id = _create_user(test_db, "User Two", "usertwo", "two@example.com", "freelancer")

    _login(client, "one@example.com")

    # 1. Send message via JSON / AJAX
    send_res = client.post(
        f"/messages/{u2_id}",
        json={"message": "Hello from AJAX real-time test!"},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert send_res.status_code == 200
    data = send_res.get_json()
    assert data["success"] is True
    assert data["message"]["text"] == "Hello from AJAX real-time test!"
    msg_id = data["message"]["id"]

    # 2. User Two logs in and polls updates
    _login(client, "two@example.com")

    poll_res = client.get(
        f"/messages/{u1_id}/updates",
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert poll_res.status_code == 200
    poll_data = poll_res.get_json()
    assert "messages" in poll_data
    assert len(poll_data["messages"]) >= 1
    assert poll_data["messages"][0]["text"] == "Hello from AJAX real-time test!"

    # 3. Polling with 'after' filter returns no newer messages
    poll_after_res = client.get(
        f"/messages/{u1_id}/updates?after={msg_id}",
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert poll_after_res.status_code == 200
    after_data = poll_after_res.get_json()
    assert len(after_data["messages"]) == 0
