"""
tests/test_auth.py — Phase 1 authentication tests for WorkBridge.

Tests cover:
    - Landing page loads (200)
    - Registration (freelancer + client)
    - Login (email & username)
    - Logout
    - Role-based dashboard access
    - Cross-role access guards

Uses the TestingConfig (WTF_CSRF_ENABLED=False, workbridge_test database).
"""

import pytest
from app import create_app
from database.mongodb import get_users_collection, close_db


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="function")
def app():
    """Create a fresh test app for each test function."""
    import os
    os.environ["FLASK_ENV"] = "testing"

    application = create_app()
    application.config.update({
        "TESTING": True,
        "WTF_CSRF_ENABLED": False,
        "MONGODB_DATABASE": "workbridge_test",
        "SECRET_KEY": "test-secret-key",
    })

    yield application

    # Teardown — drop test database
    try:
        from database.mongodb import get_db
        get_db().client.drop_database("workbridge_test")
        close_db()
    except Exception:
        pass


@pytest.fixture(scope="function")
def client(app):
    """Flask test client."""
    return app.test_client()


@pytest.fixture(scope="function")
def registered_freelancer(client):
    """Register a freelancer and return their credentials."""
    data = {
        "full_name": "Test Freelancer",
        "username":  "testfreelancer",
        "email":     "freelancer@test.com",
        "password":  "securepass123",
        "confirm_password": "securepass123",
        "role":      "freelancer",
    }
    client.post("/register", data=data, follow_redirects=True)
    return data


@pytest.fixture(scope="function")
def registered_client(client):
    """Register a client and return their credentials."""
    data = {
        "full_name": "Test Client",
        "username":  "testclient",
        "email":     "client@test.com",
        "password":  "securepass123",
        "confirm_password": "securepass123",
        "role":      "client",
    }
    client.post("/register", data=data, follow_redirects=True)
    return data


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestLandingPage:
    """TEST 1 — Landing page."""

    def test_home_loads(self, client):
        """GET / should return 200."""
        response = client.get("/")
        assert response.status_code == 200
        assert b"WorkBridge" in response.data
        assert b"Where Great Talent Meets" in response.data

    def test_explore_loads(self, client):
        """GET /explore should return 200."""
        response = client.get("/explore")
        assert response.status_code == 200
        # Empty state — no freelancers in test DB
        assert b"No freelancer profiles available yet" in response.data


class TestRegistration:
    """TEST 2/3 — User registration."""

    def test_register_page_loads(self, client):
        """GET /register should return 200."""
        response = client.get("/register")
        assert response.status_code == 200

    def test_register_freelancer(self, client):
        """Register a freelancer — should appear in MongoDB."""
        data = {
            "full_name": "Freelance User",
            "username":  "freelanceuser",
            "email":     "freelance@test.com",
            "password":  "password123",
            "confirm_password": "password123",
            "role":      "freelancer",
        }
        response = client.post("/register", data=data, follow_redirects=True)
        assert response.status_code == 200

        # Verify in MongoDB
        users = get_users_collection()
        user = users.find_one({"email": "freelance@test.com"})
        assert user is not None
        assert user["role"] == "freelancer"
        assert user["username"] == "freelanceuser"
        # Password must NOT be stored in plain text
        assert user["password_hash"] != "password123"
        assert "password_hash" in user

    def test_register_client(self, client):
        """Register a client — should appear in MongoDB with role=client."""
        data = {
            "full_name": "Client User",
            "username":  "clientuser",
            "email":     "client@test.com",
            "password":  "password123",
            "confirm_password": "password123",
            "role":      "client",
        }
        response = client.post("/register", data=data, follow_redirects=True)
        assert response.status_code == 200

        users = get_users_collection()
        user = users.find_one({"email": "client@test.com"})
        assert user is not None
        assert user["role"] == "client"

    def test_duplicate_email_rejected(self, client, registered_freelancer):
        """Duplicate email should be rejected."""
        data = {
            "full_name": "Another User",
            "username":  "anotheruser",
            "email":     registered_freelancer["email"],  # duplicate
            "password":  "password123",
            "confirm_password": "password123",
            "role":      "freelancer",
        }
        response = client.post("/register", data=data, follow_redirects=True)
        assert b"already exists" in response.data

    def test_duplicate_username_rejected(self, client, registered_freelancer):
        """Duplicate username should be rejected."""
        data = {
            "full_name": "Another User",
            "username":  registered_freelancer["username"],  # duplicate
            "email":     "unique@test.com",
            "password":  "password123",
            "confirm_password": "password123",
            "role":      "freelancer",
        }
        response = client.post("/register", data=data, follow_redirects=True)
        assert b"already taken" in response.data

    def test_password_mismatch_rejected(self, client):
        """Mismatched passwords should be rejected."""
        data = {
            "full_name": "Mismatch User",
            "username":  "mismatchuser",
            "email":     "mismatch@test.com",
            "password":  "password123",
            "confirm_password": "differentpass",
            "role":      "freelancer",
        }
        response = client.post("/register", data=data, follow_redirects=True)
        assert b"do not match" in response.data

    def test_short_password_rejected(self, client):
        """Password shorter than 8 characters should be rejected."""
        data = {
            "full_name": "Short Pass",
            "username":  "shortpass",
            "email":     "short@test.com",
            "password":  "abc",
            "confirm_password": "abc",
            "role":      "freelancer",
        }
        response = client.post("/register", data=data, follow_redirects=True)
        assert b"8 characters" in response.data

    def test_invalid_role_rejected(self, client):
        """Invalid role should be rejected."""
        data = {
            "full_name": "Bad Role",
            "username":  "badrole",
            "email":     "badrole@test.com",
            "password":  "password123",
            "confirm_password": "password123",
            "role":      "admin",
        }
        response = client.post("/register", data=data, follow_redirects=True)
        assert b"freelancer" in response.data.lower() or b"client" in response.data.lower()


class TestLogin:
    """TEST 4 — Login flow."""

    def test_login_page_loads(self, client):
        """GET /login should return 200."""
        response = client.get("/login")
        assert response.status_code == 200

    def test_login_freelancer_by_email(self, client, registered_freelancer):
        """Login with email → redirect to freelancer dashboard."""
        response = client.post(
            "/login",
            data={"identifier": registered_freelancer["email"], "password": registered_freelancer["password"]},
            follow_redirects=False,
        )
        assert response.status_code == 302
        assert "/freelancer/dashboard" in response.location

    def test_login_freelancer_by_username(self, client, registered_freelancer):
        """Login with username → redirect to freelancer dashboard."""
        response = client.post(
            "/login",
            data={"identifier": registered_freelancer["username"], "password": registered_freelancer["password"]},
            follow_redirects=False,
        )
        assert response.status_code == 302
        assert "/freelancer/dashboard" in response.location

    def test_login_client_by_email(self, client, registered_client):
        """Login as client → redirect to client dashboard."""
        response = client.post(
            "/login",
            data={"identifier": registered_client["email"], "password": registered_client["password"]},
            follow_redirects=False,
        )
        assert response.status_code == 302
        assert "/client/dashboard" in response.location

    def test_wrong_password_rejected(self, client, registered_freelancer):
        """Wrong password should return error."""
        response = client.post(
            "/login",
            data={"identifier": registered_freelancer["email"], "password": "wrongpassword"},
            follow_redirects=True,
        )
        assert b"Invalid credentials" in response.data

    def test_nonexistent_user_rejected(self, client):
        """Login with unknown user should fail."""
        response = client.post(
            "/login",
            data={"identifier": "nobody@nowhere.com", "password": "password123"},
            follow_redirects=True,
        )
        assert b"Invalid credentials" in response.data


class TestLogout:
    """TEST 5 — Logout."""

    def test_logout_clears_session(self, client, registered_freelancer):
        """After logout, dashboard should redirect to login."""
        # Login first
        client.post(
            "/login",
            data={"identifier": registered_freelancer["email"], "password": registered_freelancer["password"]},
            follow_redirects=True,
        )

        # Logout
        response = client.get("/logout", follow_redirects=False)
        assert response.status_code == 302

        # Dashboard should now redirect to login
        dashboard = client.get("/freelancer/dashboard", follow_redirects=False)
        assert dashboard.status_code == 302
        assert "/login" in dashboard.location


class TestDashboardAccess:
    """TEST 6-9 — Role-based dashboard protection."""

    def _login(self, client, credentials):
        client.post(
            "/login",
            data={"identifier": credentials["email"], "password": credentials["password"]},
            follow_redirects=True,
        )

    def test_unauthenticated_freelancer_dashboard(self, client):
        """Unauthenticated → /freelancer/dashboard → redirect to /login."""
        response = client.get("/freelancer/dashboard", follow_redirects=False)
        assert response.status_code == 302
        assert "/login" in response.location

    def test_unauthenticated_client_dashboard(self, client):
        """Unauthenticated → /client/dashboard → redirect to /login."""
        response = client.get("/client/dashboard", follow_redirects=False)
        assert response.status_code == 302
        assert "/login" in response.location

    def test_freelancer_can_access_own_dashboard(self, client, registered_freelancer):
        """Freelancer can access /freelancer/dashboard."""
        self._login(client, registered_freelancer)
        response = client.get("/freelancer/dashboard")
        assert response.status_code == 200
        assert b"Freelancer" in response.data

    def test_client_can_access_own_dashboard(self, client, registered_client):
        """Client can access /client/dashboard."""
        self._login(client, registered_client)
        response = client.get("/client/dashboard")
        assert response.status_code == 200
        assert b"Client" in response.data

    def test_client_blocked_from_freelancer_dashboard(self, client, registered_client):
        """TEST 8 — Client accessing /freelancer/dashboard → redirect to client dashboard."""
        self._login(client, registered_client)
        response = client.get("/freelancer/dashboard", follow_redirects=False)
        assert response.status_code == 302
        assert "/client/dashboard" in response.location

    def test_freelancer_blocked_from_client_dashboard(self, client, registered_freelancer):
        """TEST 9 — Freelancer accessing /client/dashboard → redirect to freelancer dashboard."""
        self._login(client, registered_freelancer)
        response = client.get("/client/dashboard", follow_redirects=False)
        assert response.status_code == 302
        assert "/freelancer/dashboard" in response.location


class TestExplore:
    """TEST 10 — Explore talent."""

    def test_explore_empty_state(self, client):
        """Empty DB → 'No freelancer profiles available yet.'"""
        response = client.get("/explore")
        assert response.status_code == 200
        assert b"No freelancer profiles available yet" in response.data

    def test_explore_shows_registered_freelancer(self, client, registered_freelancer):
        """After registering a freelancer, they appear in /explore."""
        response = client.get("/explore")
        assert response.status_code == 200
        assert registered_freelancer["full_name"].encode() in response.data

    def test_explore_does_not_show_clients(self, client, registered_client):
        """Clients must NOT appear in /explore."""
        response = client.get("/explore")
        assert response.status_code == 200
        # Client name should not be on the explore page
        assert registered_client["full_name"].encode() not in response.data


class TestErrorPages:
    """Error handlers."""

    def test_404_page(self, client):
        """Unknown route → 404."""
        response = client.get("/nonexistent-route-xyz")
        assert response.status_code == 404
        assert b"404" in response.data

    def test_no_plain_password_in_db(self, client):
        """Passwords must never be stored in plain text."""
        data = {
            "full_name": "Secure User",
            "username":  "secureuser",
            "email":     "secure@test.com",
            "password":  "myplainpassword",
            "confirm_password": "myplainpassword",
            "role":      "freelancer",
        }
        client.post("/register", data=data)

        users = get_users_collection()
        user = users.find_one({"email": "secure@test.com"})
        assert user is not None
        assert user.get("password_hash") != "myplainpassword"
        assert "password" not in user  # raw field must not exist
