import logging
from typing import Optional
from sqlalchemy import select, update
from app.db.session import db
from app.db.dao import commit_or_raise
from app.services.auth.models import User, RefreshToken

LOGGER: logging.Logger = logging.getLogger(__name__)

class UserDAO:
    """
    DAO to manage user operations
    """

    @staticmethod
    def create(
        firstname: str,
        lastname: str,
        username: str,
        email: str,
        password: str,
    ) -> User:
        """
        Create a new user        
        Args:
            username: Username
            email: User email
            password: Plain password
        Returns:
            User: Created user
        """
        user: User = User(
            firstname=firstname,
            lastname=lastname,
            username=username,
            email=email
        )
        user.set_password(password)
        db.session.add(user)
        commit_or_raise("UserDAO.create")
        return user
       
    @staticmethod
    def authenticate(username: str, password: str) -> Optional[User]:
        """
        Authenticate a user
        Args:
            username: Username
            password: Plain password
        Returns:
            User if authentication successful, None otherwise
        """
        user: Optional[User] = UserDAO.get_by_username(username)
        if user and user.check_password(password):
            return user
        return None    

    @staticmethod
    def get_by_id(user_id: int) -> Optional[User]:
        """
        Get a user by ID
        Args:
            user_id: User ID
        Returns:
            User or None if not found
        """
        return db.session.get(User, user_id)
    
    @staticmethod
    def get_by_username(username: str) -> Optional[User]:
        """
        Get a user by username
        Args:
            username: Username
        Returns:
            User or None if not found
        """
        statement = select(User).where(User.username == username)
        return db.session.scalar(statement)
    
    @staticmethod
    def get_by_email(email: str) -> Optional[User]:
        """
        Get a user by email
        Args:
            email: User email
        Returns:
            User or None if not found
        """
        statement = select(User).where(User.email == email)
        return db.session.scalar(statement)
    
    @staticmethod
    def exists_by_username(username: str) -> bool:
        """
        Check if a user exists by username
        Args:
            username: Username
        Returns:
            True if exists, False otherwise
        """
        statement = select(User.id).where(User.username == username)
        return db.session.scalar(statement) is not None
    
    @staticmethod
    def exists_by_email(email: str) -> bool:
        """
        Check if a user exists by email
        Args:
            email: User email
        Returns:
            True if exists, False otherwise
        """
        statement = select(User.id).where(User.email == email)
        return db.session.scalar(statement) is not None
    
    @staticmethod
    def update(user: User) -> User:
        """
        Update a user
        Args:
            user: User to update
        Returns:
            User: Updated user
        """
        commit_or_raise("UserDAO.update")
        return user
    
    @staticmethod
    def delete(user: User) -> None:
        """
        Delete a user
        Args:
            user: User to delete
        """
        db.session.delete(user)
        commit_or_raise("UserDAO.delete")


class RefreshTokenDAO:
    """DAO for refresh token persistence — rotation + revocation"""

    @staticmethod
    def create(user_id: int, expires_days: int) -> tuple[RefreshToken, str]:
        """Persist a new refresh token and return the (model, raw_token) pair"""
        token, raw = RefreshToken.generate(user_id, expires_days)
        db.session.add(token)
        commit_or_raise("RefreshTokenDAO.create")
        return token, raw

    @staticmethod
    def get_by_raw(raw_token: str) -> Optional[RefreshToken]:
        """Lookup a token by its raw value (hashed for comparison)"""
        token_hash = RefreshToken.hash_token(raw_token)
        statement = select(RefreshToken).where(
            RefreshToken.token_hash == token_hash,
            RefreshToken.revoked.is_(False),
        )
        return db.session.scalar(statement)

    @staticmethod
    def revoke(token: RefreshToken) -> None:
        """Mark a single token as revoked"""
        token.revoked = True
        commit_or_raise("RefreshTokenDAO.revoke")

    @staticmethod
    def revoke_all_for_user(user_id: int) -> None:
        """Revoke every active refresh token for a user (e.g. password change, suspicious activity)"""
        statement = (
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked.is_(False),
            )
            .values(revoked=True)
        )
        db.session.execute(statement)
        commit_or_raise("RefreshTokenDAO.revoke_all_for_user")
