"""
db/init_db.py
─────────────
Creates all relational database tables and seeds default synthetic users.
Can be run standalone:
    python -m backend.db.init_db
"""

from __future__ import annotations

from loguru import logger

from backend.db.database import Base, SessionLocal, engine
from backend.models import db_models  # noqa: F401 — registers all ORM tables


def init_database() -> None:
    """Create all tables if they do not exist and seed default synthetic users."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if not db.query(db_models.User).first():
            db.add_all(
                [
                    db_models.User(
                        id="user-counsel-1",
                        name="Jane Doe (Legal Counsel)",
                        role="counsel",
                        email="counsel@synthetic-legal.local",
                    ),
                    db_models.User(
                        id="user-business-1",
                        name="Alex Smith (Business Reviewer)",
                        role="business_user",
                        email="reviewer@synthetic-legal.local",
                    ),
                    db_models.User(
                        id="user-admin-1",
                        name="System Administrator",
                        role="admin",
                        email="admin@synthetic-legal.local",
                    ),
                ]
            )
            db.commit()
            logger.info("Seeded default synthetic users.")
    finally:
        db.close()


if __name__ == "__main__":
    init_database()
    print("Database initialized successfully.")

