"""Flask composition root. Service/model imports do not initialize the database."""

import logging
import os
from flask import Flask
from .config import UPLOAD_LIMIT
from .database import initialize_database, Session
from .bootstrap import import_demo_records


def create_app(*, start_jobs=False):
    if os.getenv('DATABASE_URL'):
        raise RuntimeError('PostgreSQL DATABASE_URL is unsupported; SQLite audit/review paths require SCHOLARSHIP_DB_PATH')
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    initialize_database()
    # Preserve the existing private seed behavior; public demo exclusion remains
    # separately scoped and its legacy test is retained.
    import_demo_records()
    app = Flask(__name__, static_folder=None)
    # Retain a bounded request size for administrator bulk catalogue imports.
    app.config["MAX_CONTENT_LENGTH"] = UPLOAD_LIMIT
    from .auth import init_auth

    init_auth(app)
    from .routes import bp

    from . import operations  # Registers operational routes before blueprint registration.

    app.register_blueprint(bp)
    # Error handlers must apply to errors raised before a blueprint is selected.
    from .routes import too_large

    app.register_error_handler(413, too_large)
    from .operations import install

    install(app)
    if start_jobs:
        from .jobs import start_scheduler

        start_scheduler(app)
    return app
