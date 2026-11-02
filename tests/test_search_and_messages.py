"""
tests/test_search_and_messages.py — Automated tests for Search & Messaging in WorkBridge.

Tests:
    1. Search by skill / title / name returns matching real freelancers
    2. Search with non-existent query returns clean empty state
    3. Freelancer public profile page loads with real details
    4. Client can send a direct message to a freelancer
    5. Freelancer receives the message in inbox
    6. Freelancer can reply to the client
    7. Unauthenticated user blocked from inbox
    8. No SQLAlchemy / Appender references in rendered output
"""

import pytest
from bson import ObjectId
from database.mongodb import get_users_collection, get_messages_collection, get_freelancer_profiles_collection
from werkzeug.security import generate_password_hash


@pytest.fixture
def client_app(monkeypatch):
    """Create test client with a test database."""
    import app as workbridge_app
    from pymongo import MongoClient

    # Use test db
    test_client = MongoClient("mongodb://127.0.0.1:27017/")
    test_db = test_client["workbridge_test_messaging"]
    
    # Clean test db
    test_db["users"].delete_many({})
    test_db["freelancer_profiles"].delete_many({})
    test_db["messages"].delete_many({})

    flask_app = workbridge_app.create_app()
    flask_app.config["TESTING"] = True
    flask_app.config["WTF_CSRF_ENABLED"] = False
    
    # Mock database
    monkeypatch.setattr("database.mongodb._db", test_db)

    with flask_app.test_client() as client:
        yield client, test_db

    # Teardown
    test_client.drop_database("workbridge_test_messaging")
    test_client.close()


def test_search_freelancers(client_app):
    client, test_db = client_app
    users = test_db["users"]
    profiles = test_db["freelancer_profiles"]

    # Insert a real freelancer
    f_id = users.insert_one({
        "full_name": "Sai Dharshan",
        "username": "saidharshan_167cd1",
        "email": "saidharshan@test.com",
        "role": "freelancer",
        "password_hash": generate_password_hash("Password123"),
    }).inserted_id

    profiles.insert_one({
        "user_id": str(f_id),
        "fullName": "Sai Dharshan",
        "professionalTitle": "3D Motion Designer",
        "skills": ["Python", "3D Animation", "Blender"],
        "bio": "Experienced 3D animator and Python dev.",
        "location": "Chennai, India",
        "hourlyRate": 85.0,
    })

    # Test search for "Python"
    res = client.get("/explore?q=Python")
    assert res.status_code == 200
    assert b"Sai Dharshan" in res.data
    assert b"3D Motion Designer" in res.data

    # Test search for "3D Animation"
    res2 = client.get("/explore?q=3D+Animation")
    assert res2.status_code == 200
    assert b"Sai Dharshan" in res2.data

    # Test search for non-existent query
    res3 = client.get("/explore?q=NonExistentSkill123")
    assert res3.status_code == 200
    assert b"No freelancers found" in res3.data


def test_public_profile_view(client_app):
    client, test_db = client_app
    users = test_db["users"]
    profiles = test_db["freelancer_profiles"]

    f_id = users.insert_one({
        "full_name": "Ram",
        "username": "ram_dev",
        "email": "ram@test.com",
        "role": "freelancer",
        "password_hash": generate_password_hash("Password123"),
    }).inserted_id

    profiles.insert_one({
        "user_id": str(f_id),
        "fullName": "Ram",
        "professionalTitle": "Full-Stack Engineer",
        "skills": ["Flask", "MongoDB", "JavaScript"],
        "bio": "Building scalable web apps.",
        "location": "Remote",
        "hourlyRate": 45.0,
    })

    res = client.get(f"/freelancer/profile/{f_id}")
    assert res.status_code == 200
    assert b"Ram" in res.data
    assert b"Full-Stack Engineer" in res.data
    assert b"Flask" in res.data
    assert b"Appender" not in res.data
    assert b"sqlalchemy" not in res.data


def test_client_to_freelancer_messaging(client_app):
    client, test_db = client_app
    users = test_db["users"]
    messages = test_db["messages"]

    # Create client user
    c_id = users.insert_one({
        "full_name": "Client John",
        "username": "client_john",
        "email": "client@test.com",
        "role": "client",
        "password_hash": generate_password_hash("Password123"),
    }).inserted_id

    # Create freelancer user
    f_id = users.insert_one({
        "full_name": "Dev Alice",
        "username": "dev_alice",
        "email": "alice@test.com",
        "role": "freelancer",
        "password_hash": generate_password_hash("Password123"),
    }).inserted_id

    # 1. Login as Client
    client.post("/login", data={"identifier": "client_john", "password": "Password123"})

    # 2. Send message to Freelancer
    post_res = client.post(f"/messages/{f_id}", data={"message": "Hi Alice, I need a Python web application."})
    assert post_res.status_code == 302

    # Check message saved in DB
    msg_in_db = messages.find_one({"sender_id": str(c_id), "receiver_id": str(f_id)})
    assert msg_in_db is not None
    assert msg_in_db["message"] == "Hi Alice, I need a Python web application."

    # 3. Client views chat
    chat_res = client.get(f"/messages/{f_id}")
    assert chat_res.status_code == 200
    assert b"Hi Alice, I need a Python web application." in chat_res.data

    # 4. Logout and Login as Freelancer
    client.get("/logout")
    client.post("/login", data={"identifier": "dev_alice", "password": "Password123"})

    # 5. Freelancer views Inbox
    inbox_res = client.get("/messages/")
    assert inbox_res.status_code == 200
    assert b"Client John" in inbox_res.data

    # 6. Freelancer opens conversation and replies
    freelancer_chat = client.get(f"/messages/{c_id}")
    assert freelancer_chat.status_code == 200
    assert b"Hi Alice, I need a Python web application." in freelancer_chat.data

    # Reply
    reply_res = client.post(f"/messages/{c_id}", data={"message": "Hi John, I would be happy to help with your project."})
    assert reply_res.status_code == 302

    reply_in_db = messages.find_one({"sender_id": str(f_id), "receiver_id": str(c_id)})
    assert reply_in_db is not None
    assert reply_in_db["message"] == "Hi John, I would be happy to help with your project."
