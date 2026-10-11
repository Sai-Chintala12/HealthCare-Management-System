import os
from flask import Flask, jsonify
from .extensions import db, jwt, cors


def create_app():
    app = Flask(__name__)
    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ["DATABASE_URL"]
    app.config["JWT_SECRET_KEY"] = os.environ["JWT_SECRET_KEY"]
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = 60 * 60
    app.config["APP_TZ"] = os.environ.get("APP_TZ", "America/New_York")
    app.config["UPLOAD_DIR"] = os.environ.get("UPLOAD_DIR", "/data/uploads")
    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

    db.init_app(app)
    jwt.init_app(app)
    cors.init_app(app)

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

    @app.errorhandler(413)
    def too_large(_):
        return jsonify(error="File is larger than 15 MB"), 413

    @app.get("/api/ping")
    def ping():
        return {"status": "ok"}

    with app.app_context():
        db.create_all()

    return app