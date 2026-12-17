from sqlalchemy.exc import SQLAlchemyError
from app.db.session import db
from app.core.errors.handlers import DatabaseError


def commit_or_raise(operation: str) -> None:
    """Commit a DAO transaction with the same rollback and error contract."""
    try:
        db.session.commit()
    except SQLAlchemyError as error:
        db.session.rollback()
        raise DatabaseError(f"{operation}: database operation failed") from error
