"""
app.py — WorkBridge Flask application factory and entry point.

Run in development:
    python app.py

Or with Flask CLI:
    flask run
"""

import logging
import os

from flask import Flask, render_template
from flask_wtf.csrf import CSRFProtect

from config import get_config
from database.mongodb import init_db, close_db
from routes.main import main_bp
from routes.auth import auth_bp
from routes.freelancer import freelancer_bp
from routes.client import client_bp
from routes.messages import messages_bp
from routes.jobs import jobs_bp
from routes.contracts import contracts_bp
from routes.notifications import notifications_bp
from routes.reviews import reviews_bp
from routes.payments import payments_bp

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# CSRF protection (module-level so it can be used across blueprints)
# ---------------------------------------------------------------------------

csrf = CSRFProtect()


# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------

def create_app(config_class=None) -> Flask:
    """
    Create and configure the Flask application.

    Args:
        config_class: Optional configuration class, name string (e.g. 'development',
                      'testing', 'production'), or config object. Defaults to get_config().

    Returns:
        Configured Flask app instance.
    """
    app = Flask(__name__)

    # Load config from environment or provided argument
    if config_class is None:
        cfg = get_config()
    elif isinstance(config_class, str):
        from config import config_map, DevelopmentConfig
        cfg = config_map.get(config_class.lower(), DevelopmentConfig)
    else:
        cfg = config_class

    app.config.from_object(cfg)

    # Initialise CSRF protection
    csrf.init_app(app)

    # Initialise MongoDB (single connection, reused across requests)
    init_db(app)

    # Register blueprints
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(freelancer_bp)
    app.register_blueprint(client_bp)
    app.register_blueprint(messages_bp)
    app.register_blueprint(jobs_bp)
    app.register_blueprint(contracts_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(reviews_bp)
    app.register_blueprint(payments_bp)

    # Context processor for global unread notifications count
    @app.context_processor
    def inject_notifications_count():
        from flask import session
        from services.notifications import get_unread_notifications_count
        count = 0
        if "user_id" in session:
            count = get_unread_notifications_count(session["user_id"])
        return {"unread_notifications_count": count}

    # ---------------------------------------------------------------------------
    # Security Response Headers
    # ---------------------------------------------------------------------------
    @app.after_request
    def set_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    # ---------------------------------------------------------------------------
    # Lightweight Health Check Endpoint
    # ---------------------------------------------------------------------------
    @app.route("/health", methods=["GET"])
    def health_check():
        """
        Lightweight health check endpoint.
        Returns status 200 with JSON status='healthy', database='connected'.
        If database ping fails, returns status 503 with status='unhealthy'.
        Does NOT expose credentials, hostnames, or internal URIs.
        """
        from flask import jsonify
        db_status = "connected"
        overall_status = "healthy"
        code = 200
        try:
            from database.mongodb import get_db
            db = get_db()
            db.command("ping")
        except Exception as exc:
            logger.warning("Health check DB ping failed: %s", exc)
            db_status = "disconnected"
            overall_status = "degraded"
            code = 503

        return jsonify({
            "status": overall_status,
            "database": db_status,
        }), code

    # ---------------------------------------------------------------------------
    # Custom Error Handlers
    # ---------------------------------------------------------------------------
    def _wants_json():
        from flask import request
        return (
            request.is_json
            or request.path.startswith("/api/")
            or request.headers.get("X-Requested-With") == "XMLHttpRequest"
            or "application/json" in request.headers.get("Accept", "")
        )

    @app.errorhandler(400)
    def bad_request(error):
        if _wants_json():
            from flask import jsonify
            return jsonify({"error": "Bad request.", "status_code": 400}), 400
        return render_template("errors/400.html"), 400

    @app.errorhandler(401)
    def unauthorized(error):
        if _wants_json():
            from flask import jsonify
            return jsonify({"error": "Authentication required.", "status_code": 401}), 401
        return render_template("errors/401.html"), 401

    @app.errorhandler(403)
    def forbidden(error):
        if _wants_json():
            from flask import jsonify
            return jsonify({"error": "Access forbidden.", "status_code": 403}), 403
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        if _wants_json():
            from flask import jsonify
            return jsonify({"error": "Resource not found.", "status_code": 404}), 404
        return render_template("errors/404.html"), 404

    @app.errorhandler(405)
    def method_not_allowed(error):
        if _wants_json():
            from flask import jsonify
            return jsonify({"error": "Method not allowed.", "status_code": 405}), 405
        return render_template("errors/405.html"), 405

    @app.errorhandler(413)
    def request_entity_too_large(error):
        if _wants_json():
            from flask import jsonify
            return jsonify({"error": "Uploaded file is too large (max 16 MB).", "status_code": 413}), 413
        return render_template("errors/413.html"), 413

    @app.errorhandler(429)
    def too_many_requests(error):
        if _wants_json():
            from flask import jsonify
            return jsonify({"error": "Too many requests. Please slow down.", "status_code": 429}), 429
        return render_template("errors/429.html"), 429

    @app.errorhandler(500)
    def server_error(error):
        logger.error("Internal server error: %s", error)
        if _wants_json():
            from flask import jsonify
            return jsonify({"error": "Internal server error.", "status_code": 500}), 500
        return render_template("errors/500.html"), 500

    # ---------------------------------------------------------------------------
    # Teardown — close MongoDB on app context teardown
    # ---------------------------------------------------------------------------

    @app.teardown_appcontext
    def teardown_db(exception):
        # Connection is kept alive across requests (singleton pattern).
        # Only close if the app is being fully torn down (e.g. in tests).
        pass  # close_db() is called explicitly where needed (e.g. test teardown)

    logger.info(
        "WorkBridge app created — env: %s | db: %s",
        os.environ.get("FLASK_ENV", "development"),
        app.config.get("MONGODB_DATABASE"),
    )

    return app


# ---------------------------------------------------------------------------
# Entry point & Lazy Application Proxy
# ---------------------------------------------------------------------------

_app: Flask | None = None


def get_app() -> Flask:
    """Return singleton app instance, creating it lazily if needed."""
    global _app
    if _app is None:
        _app = create_app()
    return _app


def __getattr__(name: str):
    """
    Support WSGI servers (e.g. gunicorn app:app) and direct `from app import app`
    lazily without eagerly initializing database connections upon module import.
    """
    if name == "app":
        return get_app()
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")


if __name__ == "__main__":
    app = get_app()
    debug_mode = os.environ.get("FLASK_DEBUG", "True").lower() in ("true", "1", "yes")
    app.run(host="127.0.0.1", port=5000, debug=debug_mode)
