"""
database/mongodb.py — MongoDB connection manager for WorkBridge.

Provides a single, reusable PyMongo client.
Collections are accessed through module-level helpers.
"""

from __future__ import annotations

import logging
from typing import Optional

from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.database import Database
from pymongo.errors import ConnectionFailure, ConfigurationError

logger = logging.getLogger(__name__)

# Module-level singletons — initialised once via init_db()
_client: Optional[MongoClient] = None
_db: Optional[Database] = None


def init_db(app) -> None:
    """
    Initialise the MongoDB client using the Flask app's config.

    Call this once inside the app factory (create_app).
    """
    global _client, _db

    uri: str = app.config["MONGODB_URI"]
    db_name: str = app.config["MONGODB_DATABASE"]

    timeout_ms = 1000 if app.config.get("TESTING") else 5000

    try:
        _client = MongoClient(
            uri,
            serverSelectionTimeoutMS=timeout_ms,
            connectTimeoutMS=timeout_ms,
        )
        # Verify the connection is alive
        _client.admin.command("ping")
        _db = _client[db_name]
        logger.info("MongoDB connected → database: '%s'", db_name)
        ensure_indexes()
    except ConnectionFailure as exc:
        logger.error("MongoDB connection failed: %s", exc)
        if app.config.get("TESTING"):
            logger.warning("MongoDB ping failed in TESTING mode: %s. Continuing.", exc)
            return
        raise
    except ConfigurationError as exc:
        logger.error("MongoDB configuration error: %s", exc)
        if app.config.get("TESTING"):
            logger.warning("MongoDB config error in TESTING mode: %s. Continuing.", exc)
            return
        raise


def get_db() -> Database:
    """Return the active MongoDB database instance."""
    if _db is None:
        raise RuntimeError(
            "Database not initialised. Call init_db(app) inside create_app()."
        )
    return _db


def get_users_collection() -> Collection:
    """Return the 'users' collection."""
    return get_db()["users"]


def get_freelancer_profiles_collection() -> Collection:
    """Return the 'freelancer_profiles' collection."""
    return get_db()["freelancer_profiles"]


def get_messages_collection() -> Collection:
    """Return the 'messages' collection."""
    return get_db()["messages"]


def get_jobs_collection() -> Collection:
    """Return the 'jobs' collection."""
    return get_db()["jobs"]


def get_proposals_collection() -> Collection:
    """Return the 'proposals' collection."""
    return get_db()["proposals"]


def get_contracts_collection() -> Collection:
    """Return the 'contracts' collection."""
    return get_db()["contracts"]


def get_milestones_collection() -> Collection:
    """Return the 'milestones' collection."""
    return get_db()["milestones"]


def get_contract_activities_collection() -> Collection:
    """Return the 'contract_activities' collection."""
    return get_db()["contract_activities"]


def get_reviews_collection() -> Collection:
    """Return the 'reviews' collection."""
    return get_db()["reviews"]


def get_notifications_collection() -> Collection:
    """Return the 'notifications' collection."""
    return get_db()["notifications"]


def get_payments_collection() -> Collection:
    """Return the 'payments' collection."""
    return get_db()["payments"]


def ensure_indexes() -> None:
    """Create necessary MongoDB indexes for performance and data integrity."""
    if _db is None:
        return
    try:
        # Users indexes
        users = _db["users"]
        users.create_index("email", unique=True)
        users.create_index("username", unique=True)

        # Jobs indexes
        jobs = _db["jobs"]
        jobs.create_index("client_id")
        jobs.create_index([("status", 1), ("created_at", -1)])
        jobs.create_index("category")
        jobs.create_index("budget_type")

        # Proposals indexes
        proposals = _db["proposals"]
        proposals.create_index([("job_id", 1), ("freelancer_id", 1)], unique=True)
        proposals.create_index([("client_id", 1), ("status", 1)])
        proposals.create_index([("freelancer_id", 1), ("created_at", -1)])
        proposals.create_index([("job_id", 1), ("status", 1)])

        # Contracts indexes
        contracts = _db["contracts"]
        contracts.create_index([("client_id", 1), ("status", 1)])
        contracts.create_index([("freelancer_id", 1), ("status", 1)])
        contracts.create_index("job_id")
        contracts.create_index("proposal_id")

        # Milestones indexes
        milestones = _db["milestones"]
        milestones.create_index([("contract_id", 1), ("status", 1)])
        milestones.create_index("contract_id")

        # Activities indexes
        activities = _db["contract_activities"]
        activities.create_index([("contract_id", 1), ("created_at", -1)])

        # Reviews indexes
        reviews = _db["reviews"]
        reviews.create_index([("contract_id", 1), ("reviewer_id", 1)], unique=True)
        reviews.create_index("reviewee_id")
        reviews.create_index("contract_id")

        # Notifications indexes
        notifications = _db["notifications"]
        notifications.create_index([("user_id", 1), ("is_read", 1), ("created_at", -1)])
        notifications.create_index([("user_id", 1), ("created_at", -1)])

        # Payments indexes
        payments = _db["payments"]
        payments.create_index([("contract_id", 1), ("status", 1)])
        payments.create_index("client_id")
        payments.create_index("freelancer_id")
        payments.create_index("payment_reference", unique=True)

        logger.info("MongoDB indexes verified.")
    except Exception as exc:
        logger.warning("Could not create/verify indexes: %s", exc)


def close_db() -> None:
    """Close the MongoDB client connection gracefully."""
    global _client, _db
    if _client is not None:
        _client.close()
        _client = None
        _db = None
        logger.info("MongoDB connection closed.")
