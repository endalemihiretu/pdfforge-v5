"""
extensions.py
Flask extensions initialisation and DB session helpers.
Imported by both the Flask app and Celery workers.
"""
from __future__ import annotations
import os
from contextlib import contextmanager


def init_db(app):
    """Initialise SQLAlchemy with the Flask app and create tables."""
    from models import db
    db.init_app(app)
    with app.app_context():
        db.create_all()


def get_db_url() -> str:
    """
    Build database URL from environment variables.
    Supports PostgreSQL (production) and SQLite (development/testing).
    """
    # PostgreSQL
    pg_url = os.environ.get("DATABASE_URL")
    if pg_url:
        # Heroku/Railway prefix fix
        if pg_url.startswith("postgres://"):
            pg_url = pg_url.replace("postgres://", "postgresql://", 1)
        return pg_url

    # SQLite fallback (dev only)
    db_path = os.environ.get("SQLITE_PATH", "storage/pdfforge.db")
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    return f"sqlite:///{db_path}"


@contextmanager
def get_db_session():
    """
    Context manager for database sessions in Celery workers
    (outside Flask request context).
    """
    from models import db
    from sqlalchemy.orm import Session
    from sqlalchemy import create_engine

    engine = create_engine(get_db_url())
    with Session(engine) as session:
        try:
            yield session
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
