
from collections.abc import Generator

from sqlalchemy.orm import DeclarativeBase, Session

from app.db.session import SessionLocal


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()
