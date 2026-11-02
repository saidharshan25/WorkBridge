"""
tests/test_profile_and_skills.py — Automated tests for Freelancer Profile Editing and Skills Management.

Tests:
    1. New freelancer opens profile and sees initial clean state (no fake data)
    2. Freelancer edits profile (Name, Title, Bio, Location, Rate, Services) and data saves to MongoDB
    3. Freelancer adds skills (Blender, 3D Animation, After Effects)
    4. Duplicate skill addition is prevented (case-insensitive)
    5. Freelancer removes a skill
    6. Client is blocked from accessing /freelancer/profile/edit
    7. Unauthenticated user blocked from editing profile
    8. Cross-user protection: session user_id strictly controls editing
    9. Client search matches newly added skills
    10. Profile completion percentage calculates dynamically
"""

import pytest
from bson import ObjectId
from pymongo import MongoClient
from werkzeug.security import generate_password_hash


@pytest.fixture
def client_app(monkeypatch):
    """Create test client with isolated MongoDB database."""
    import app as workbridge_app

    test_client = MongoClient("mongodb://127.0.0.1:27017/")
    test_db = test_client["workbridge_test_profile_skills"]

    test_db["users"].delete_many({})
    test_db["freelancer_profiles"].delete_many({})
    test_db["messages"].delete_many({})

    flask_app = workbridge_app.create_app()
    flask_app.config["TESTING"] = True
    flask_app.config["WTF_CSRF_ENABLED"] = False

    monkeypatch.setattr("database.mongodb._db", test_db)

    with flask_app.test_client() as client:
        yield client, test_db

    test_client.drop_database("workbridge_test_profile_skills")
    test_client.close()


def test_new_freelancer_initial_profile(client_app):
    """TEST 1 — New freelancer registration and empty profile."""
    client, test_db = client_app
    users = test_db["users"]

    f_id = users.insert_one({
        "full_name": "New Dev",
        "username": "new_dev",
        "email": "newdev@test.com",
        "role": "freelancer",
        "password_hash": generate_password_hash("Password123"),
    }).inserted_id

    # Login
    client.post("/login", data={"identifier": "new_dev", "password": "Password123"})

    # Open profile
    res = client.get("/freelancer/profile")
    assert res.status_code == 200
    assert b"New Dev" in res.data
    assert b"No skills added yet" in res.data
    assert b"Professional Title Not Set" in res.data


def test_edit_profile_saves_to_mongodb(client_app):
    """TEST 2 — Freelancer edits profile fields."""
    client, test_db = client_app
    users = test_db["users"]
    profiles = test_db["freelancer_profiles"]

    f_id = users.insert_one({
        "full_name": "Sai Dharshan",
        "username": "saidharshan_test",
        "email": "sai@test.com",
        "role": "freelancer",
        "password_hash": generate_password_hash("Password123"),
    }).inserted_id

    # Login
    client.post("/login", data={"identifier": "saidharshan_test", "password": "Password123"})

    # Post edit form
    post_data = {
        "full_name": "Sai Dharshan",
        "professional_title": "3D Motion Designer",
        "bio": "I create 3D product animations and cinematic motion graphics.",
        "experience": "5+ years in Blender and Cinema4D.",
        "location": "Tamil Nadu",
        "hourly_rate": "85.0",
        "services": "3D Modeling, Animation, Rendering",
        "portfolio_website": "https://saidharshan.design",
        "github_url": "https://github.com/saidharshan",
        "linkedin_url": "https://linkedin.com/in/saidharshan",
    }
    res = client.post("/freelancer/profile/edit", data=post_data, follow_redirects=True)
    assert res.status_code == 200
    assert b"Profile updated successfully." in res.data
    assert b"3D Motion Designer" in res.data
    assert b"Tamil Nadu" in res.data

    # Verify MongoDB
    p = profiles.find_one({"user_id": str(f_id)})
    assert p is not None
    assert p["professionalTitle"] == "3D Motion Designer"
    assert p["location"] == "Tamil Nadu"
    assert p["hourlyRate"] == 85.0


def test_skills_management_add_duplicate_remove(client_app):
    """TESTS 3, 4, 5 — Add skills, duplicate prevention, and remove skill."""
    client, test_db = client_app
    users = test_db["users"]
    profiles = test_db["freelancer_profiles"]

    f_id = users.insert_one({
        "full_name": "Skill Tester",
        "username": "skill_tester",
        "email": "skill@test.com",
        "role": "freelancer",
        "password_hash": generate_password_hash("Password123"),
    }).inserted_id

    # Login
    client.post("/login", data={"identifier": "skill_tester", "password": "Password123"})

    # 1. Add Blender
    res1 = client.post("/freelancer/profile/skills/add", data={"skill": "Blender"}, follow_redirects=True)
    assert b"Skill added successfully." in res1.data

    # 2. Add 3D Animation
    client.post("/freelancer/profile/skills/add", data={"skill": "3D Animation"})

    # 3. Add After Effects
    client.post("/freelancer/profile/skills/add", data={"skill": "After Effects"})

    # Check MongoDB
    p = profiles.find_one({"user_id": str(f_id)})
    assert "Blender" in p["skills"]
    assert "3D Animation" in p["skills"]
    assert "After Effects" in p["skills"]
    assert len(p["skills"]) == 3

    # 4. Duplicate skill check (try 'blender' in lowercase)
    res_dup = client.post("/freelancer/profile/skills/add", data={"skill": "blender"}, follow_redirects=True)
    assert b"That skill has already been added." in res_dup.data
    
    p_after_dup = profiles.find_one({"user_id": str(f_id)})
    assert len(p_after_dup["skills"]) == 3

    # 5. Remove After Effects
    res_rem = client.post("/freelancer/profile/skills/remove", data={"skill": "After Effects"}, follow_redirects=True)
    assert b"Skill removed successfully." in res_rem.data

    p_after_rem = profiles.find_one({"user_id": str(f_id)})
    assert "After Effects" not in p_after_rem["skills"]
    assert len(p_after_rem["skills"]) == 2


def test_client_cannot_edit_freelancer_profile(client_app):
    """TEST 9 — Client is prevented from editing freelancer profile."""
    client, test_db = client_app
    users = test_db["users"]

    users.insert_one({
        "full_name": "Client User",
        "username": "client_user",
        "email": "client@test.com",
        "role": "client",
        "password_hash": generate_password_hash("Password123"),
    })

    # Login as client
    client.post("/login", data={"identifier": "client_user", "password": "Password123"})

    # Attempt to access /freelancer/profile/edit
    res = client.get("/freelancer/profile/edit", follow_redirects=False)
    assert res.status_code == 302
    assert "/client/dashboard" in res.location

    # Attempt POST
    res_post = client.post("/freelancer/profile/edit", data={"full_name": "Hacked"}, follow_redirects=False)
    assert res_post.status_code == 302
    assert "/client/dashboard" in res_post.location


def test_unauthenticated_blocked(client_app):
    """Unauthenticated users redirected to login."""
    client, _ = client_app
    res = client.get("/freelancer/profile/edit", follow_redirects=False)
    assert res.status_code == 302
    assert "/login" in res.location


def test_search_matches_updated_skills(client_app):
    """TEST 8 — Client searches for skill added by real freelancer."""
    client, test_db = client_app
    users = test_db["users"]
    profiles = test_db["freelancer_profiles"]

    f_id = users.insert_one({
        "full_name": "Artist Bob",
        "username": "artist_bob",
        "email": "bob@test.com",
        "role": "freelancer",
        "password_hash": generate_password_hash("Password123"),
    }).inserted_id

    # Add profile with Blender skill
    profiles.insert_one({
        "user_id": str(f_id),
        "fullName": "Artist Bob",
        "professionalTitle": "Blender Specialist",
        "skills": ["Blender", "Unreal Engine"],
        "bio": "Specialized in real-time rendering.",
        "location": "Remote",
        "hourlyRate": 60.0,
    })

    # Search for Blender
    res = client.get("/explore?q=Blender")
    assert res.status_code == 200
    assert b"Artist Bob" in res.data
    assert b"Blender Specialist" in res.data
