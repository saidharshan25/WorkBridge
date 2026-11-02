"""
routes/auth.py — Authentication routes for WorkBridge.

Handles:
    GET/POST  /register  — new user registration (freelancer or client)
    GET/POST  /login     — user login by email or username
    GET       /logout    — session clear and redirect
"""

import re
import logging
from datetime import datetime, timezone

from bson import ObjectId
from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    request,
    session,
    flash,
)
from werkzeug.security import generate_password_hash, check_password_hash

from database.mongodb import get_users_collection

logger = logging.getLogger(__name__)

auth_bp = Blueprint("auth", __name__)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

ALLOWED_ROLES = {"freelancer", "client"}
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LENGTH = 8


def _validate_registration(form: dict) -> list[str]:
    """
    Validate registration form data.
    Returns a list of error messages (empty = valid).
    """
    errors: list[str] = []

    full_name = form.get("full_name", "").strip()
    username = form.get("username", "").strip()
    email = form.get("email", "").strip().lower()
    password = form.get("password", "")
    confirm = form.get("confirm_password", "")
    role = form.get("role", "").strip().lower()

    # Required
    if not full_name:
        errors.append("Full name is required.")
    if not username:
        errors.append("Username is required.")
    if not email:
        errors.append("Email address is required.")
    if not password:
        errors.append("Password is required.")
    if not role:
        errors.append("Account type is required.")

    # Format
    if email and not EMAIL_REGEX.match(email):
        errors.append("Please enter a valid email address.")

    if password and len(password) < MIN_PASSWORD_LENGTH:
        errors.append(
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters long."
        )

    if password and confirm and password != confirm:
        errors.append("Passwords do not match.")

    if role and role not in ALLOWED_ROLES:
        errors.append("Account type must be 'freelancer' or 'client'.")

    # Return early if basic validation failed — avoids DB calls with bad data
    if errors:
        return errors

    # Uniqueness checks (case-insensitive)
    users = get_users_collection()
    if users.find_one({"username": {"$regex": f"^{re.escape(username)}$", "$options": "i"}}):
        errors.append("That username is already taken.")
    if users.find_one({"email": email}):
        errors.append("An account with that email already exists.")

    return errors


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    """User registration — freelancer or client."""

    # Redirect already-logged-in users
    if "user_id" in session:
        role = session.get("role")
        if role == "freelancer":
            return redirect(url_for("freelancer.dashboard"))
        return redirect(url_for("client.dashboard"))

    # Pre-fill role from query string (e.g. /register?role=freelancer)
    prefill_role = request.args.get("role", "").lower()
    if prefill_role not in ALLOWED_ROLES:
        prefill_role = ""

    if request.method == "POST":
        form = request.form

        errors = _validate_registration(form)
        if errors:
            for err in errors:
                flash(err, "error")
            return render_template(
                "register.html",
                prefill_role=form.get("role", prefill_role),
                form_data=form,
            )

        # All valid — create the user document
        full_name = form["full_name"].strip()
        username = form["username"].strip()
        email = form["email"].strip().lower()
        password = form["password"]
        role = form["role"].strip().lower()

        user_doc = {
            "full_name": full_name,
            "username": username,
            "email": email,
            "password_hash": generate_password_hash(password),
            "role": role,
            "created_at": datetime.now(timezone.utc),
        }

        users = get_users_collection()
        result = users.insert_one(user_doc)
        logger.info(
            "New user registered: id=%s role=%s", result.inserted_id, role
        )

        flash(
            f"Account created successfully! Welcome to WorkBridge. Please log in.",
            "success",
        )
        return redirect(url_for("auth.login"))

    return render_template("register.html", prefill_role=prefill_role, form_data={})


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Login by email or username + password."""

    # Redirect already-logged-in users
    if "user_id" in session:
        role = session.get("role")
        if role == "freelancer":
            return redirect(url_for("freelancer.dashboard"))
        return redirect(url_for("client.dashboard"))

    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")

        if not identifier or not password:
            flash("Please enter your email/username and password.", "error")
            return render_template("login.html", identifier=identifier)

        users = get_users_collection()

        # Try email first, then username (case-insensitive)
        user = users.find_one({"email": identifier.lower()})
        if not user:
            user = users.find_one(
                {"username": {"$regex": f"^{re.escape(identifier)}$", "$options": "i"}}
            )

        if not user or not check_password_hash(user["password_hash"], password):
            flash("Invalid credentials. Please check your email/username and password.", "error")
            return render_template("login.html", identifier=identifier)

        # Store minimal identity in session — never store the password
        session.clear()
        session["user_id"] = str(user["_id"])
        session["role"] = user["role"]
        session["full_name"] = user["full_name"]
        session.permanent = True

        logger.info(
            "User logged in: id=%s role=%s", user["_id"], user["role"]
        )

        flash(f"Welcome back, {user['full_name'].split()[0]}!", "success")

        # Role-based redirect
        if user["role"] == "freelancer":
            return redirect(url_for("freelancer.dashboard"))
        return redirect(url_for("client.dashboard"))

    return render_template("login.html", identifier="")


@auth_bp.route("/logout")
def logout():
    """Clear session and redirect to home."""
    name = session.get("full_name", "")
    session.clear()
    if name:
        flash(f"You have been logged out. See you soon, {name.split()[0]}!", "info")
    return redirect(url_for("main.home"))
