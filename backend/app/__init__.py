import os
from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException
from .extensions import db, jwt, cors, limiter, migrate


def create_app():
    app = Flask(__name__)
    secret = os.environ["JWT_SECRET_KEY"]
    if len(secret) < 32:
        raise RuntimeError("JWT_SECRET_KEY must be at least 32 characters. "
                           "Generate one with: openssl rand -hex 32")

    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ["DATABASE_URL"]
    app.config["JWT_SECRET_KEY"] = secret
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = 60 * 60
    app.config["APP_TZ"] = os.environ.get("APP_TZ", "America/New_York")
    app.config["UPLOAD_DIR"] = os.environ.get("UPLOAD_DIR", "/data/uploads")
    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024
    app.config["SMTP_HOST"] = os.environ.get("SMTP_HOST", "mailhog")
    app.config["SMTP_PORT"] = int(os.environ.get("SMTP_PORT", "1025"))
    app.config["SMTP_USER"] = os.environ.get("SMTP_USER", "")
    app.config["SMTP_PASSWORD"] = os.environ.get("SMTP_PASSWORD", "")
    app.config["MAIL_FROM"] = os.environ.get("MAIL_FROM", "CareConnect <no-reply@careconnect.local>")
    app.config["APP_URL"] = os.environ.get("APP_URL", "http://localhost:5173")
    app.config["MAIL_LOG_LINKS"] = os.environ.get("MAIL_LOG_LINKS", "0") == "1"
    app.config["ANTHROPIC_API_KEY"] = os.environ.get("ANTHROPIC_API_KEY", "")
    app.config["AI_MODEL"] = os.environ.get("AI_MODEL", "claude-sonnet-5-5")
    app.config["RATELIMIT_STORAGE_URI"] = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")
    app.config["RATELIMIT_ENABLED"] = os.environ.get("RATELIMIT_ENABLED", "1") == "1"
    hops = int(os.environ.get("PROXY_HOPS", "0"))
    if hops:
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=hops)

    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    cors.init_app(app, origins=[app.config["APP_URL"]])
    limiter.init_app(app)

    @jwt.token_in_blocklist_loader
    def token_revoked(_header, payload):
        """Tokens issued before a password change, or for a deleted user, stop working."""
        from .models import User
        user = db.session.get(User, int(payload["sub"]))
        if not user or user.deleted_at:
            return True
        changed = user.password_changed_at
        return bool(changed and payload["iat"] < int(changed.timestamp()))

    from .routes.auth import auth_bp
    from .routes.care import care_bp
    from .routes.devices import devices_bp
    from .routes.health import health_bp
    from .routes.sugar import sugar_bp
    from .routes.documents import documents_bp
    from .routes.record import record_bp
    from .routes.privacy import privacy_bp
    from .routes.history import history_bp
    from .routes.appointments import appointments_bp
    from .routes.hospitals import hospitals_bp
    from .routes.helpdesk import helpdesk_bp
    from .routes.account import account_bp
    from .routes.notifications import notifications_bp
    from .routes.ai import ai_bp
    from .routes.dashboard import dashboard_bp

    app.register_blueprint(dashboard_bp, url_prefix="/api")
    app.register_blueprint(ai_bp, url_prefix="/api")
    app.register_blueprint(notifications_bp, url_prefix="/api")
    app.register_blueprint(account_bp, url_prefix="/api")
    app.register_blueprint(helpdesk_bp, url_prefix="/api")
    app.register_blueprint(hospitals_bp, url_prefix="/api")
    app.register_blueprint(appointments_bp, url_prefix="/api")
    app.register_blueprint(history_bp, url_prefix="/api")
    app.register_blueprint(privacy_bp, url_prefix="/api")
    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(care_bp, url_prefix="/api")
    app.register_blueprint(devices_bp, url_prefix="/api")
    app.register_blueprint(health_bp, url_prefix="/api")
    app.register_blueprint(sugar_bp, url_prefix="/api")
    app.register_blueprint(documents_bp, url_prefix="/api")
    app.register_blueprint(record_bp, url_prefix="/api")

    @app.after_request
    def finish(resp):
        """Send queued emails only if the request succeeded, and add security headers."""
        from .notify import deliver_pending, discard_pending
        (deliver_pending if resp.status_code < 400 else discard_pending)()
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        return resp

    # ---------- errors: always JSON, never an HTML page ----------

    @app.errorhandler(429)
    def too_many(_):
        return jsonify(error="Too many attempts. Please wait a few minutes and try again."), 429

    @app.errorhandler(413)
    def too_large(_):
        return jsonify(error="File is larger than 15 MB"), 413

    @app.errorhandler(HTTPException)
    def http_error(e):
        message = "Not found" if e.code == 404 else (e.description or "Request failed")
        return jsonify(error=message), e.code

    @app.errorhandler(Exception)
    def crash(_e):
        app.logger.exception("Unhandled error")
        db.session.rollback()
        return jsonify(error="Something went wrong. Please try again."), 500

    @app.get("/api/ping")
    def ping():
        return {"status": "ok"}

    return app