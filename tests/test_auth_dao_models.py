from datetime import datetime, timedelta
from unittest.mock import Mock
import pytest
from sqlalchemy.exc import SQLAlchemyError
from app.core.errors.handlers import APIError
from app.services.auth.dao import RefreshTokenDAO, UserDAO
from app.services.auth.models import RefreshToken, User

pytestmark = [pytest.mark.auth, pytest.mark.unit]


@pytest.fixture
def failing_commit(db_session, monkeypatch):
    session = db_session()
    commit = Mock(side_effect=SQLAlchemyError("simulated database failure"))
    rollback = Mock()
    monkeypatch.setattr(session, "commit", commit)
    monkeypatch.setattr(session, "rollback", rollback)
    return commit, rollback


class TestAuthDAOCommitFailures:

    def test_user_create_rolls_back_and_reports_database_error(
        self, user_data, failing_commit
    ):
        with pytest.raises(APIError) as error:
            UserDAO.create(**user_data)
        assert error.value.code == 500
        assert error.value.message == "Database error"
        commit, rollback = failing_commit
        commit.assert_called_once_with()
        rollback.assert_called_once_with()

    def test_user_update_rolls_back_and_reports_database_error(
        self, test_user, failing_commit
    ):
        with pytest.raises(APIError) as error:
            UserDAO.update(test_user)

        assert error.value.code == 500
        commit, rollback = failing_commit
        commit.assert_called_once_with()
        rollback.assert_called_once_with()

    def test_user_delete_rolls_back_and_reports_database_error(
        self, test_user, failing_commit
    ):
        with pytest.raises(APIError) as error:
            UserDAO.delete(test_user)

        assert error.value.code == 500
        commit, rollback = failing_commit
        commit.assert_called_once_with()
        rollback.assert_called_once_with()

    def test_refresh_token_create_rolls_back_and_reports_database_error(
        self, test_user, failing_commit
    ):
        with pytest.raises(APIError) as error:
            RefreshTokenDAO.create(test_user.id, expires_days=30)

        assert error.value.code == 500
        commit, rollback = failing_commit
        commit.assert_called_once_with()
        rollback.assert_called_once_with()

    def test_refresh_token_revoke_rolls_back_and_reports_database_error(
        self, failing_commit
    ):
        token = RefreshToken(
            user_id=1,
            token_hash="a" * 64,
            expires_at=datetime.utcnow() + timedelta(days=1),
            revoked=False,
        )

        with pytest.raises(APIError) as error:
            RefreshTokenDAO.revoke(token)

        assert error.value.code == 500
        assert token.revoked is True
        commit, rollback = failing_commit
        commit.assert_called_once_with()
        rollback.assert_called_once_with()


class TestUserModel:

    def test_password_is_hashed_and_verifies_correctly(self):
        user = User(
            firstname="Ada",
            lastname="Lovelace",
            username="ada",
            email="ada@example.com",
            password="",
        )

        user.set_password("SafePassword123!")

        assert user.password != "SafePassword123!"
        assert user.check_password("SafePassword123!") is True
        assert user.check_password("wrong-password") is False

    def test_absolute_profile_picture_url_is_preserved(self):
        user = User(
            firstname="Ada",
            lastname="Lovelace",
            username="ada",
            email="ada@example.com",
            password="hash",
            profile_picture="https://cdn.example.com/avatar.png",
        )

        assert user.get_profile_picture_url("http://localhost") == (
            "https://cdn.example.com/avatar.png"
        )


class TestRefreshTokenModel:

    def test_generated_token_persists_only_hash_and_is_valid(self):
        token, raw_token = RefreshToken.generate(user_id=5, expires_days=30)

        assert token.user_id == 5
        assert token.token_hash == RefreshToken.hash_token(raw_token)
        assert token.token_hash != raw_token
        assert len(token.token_hash) == 64
        assert token.is_valid() is True

    @pytest.mark.parametrize(
        ("revoked", "expires_at"),
        [
            (True, datetime.utcnow() + timedelta(days=1)),
            (False, datetime.utcnow() - timedelta(seconds=1)),
        ],
    )
    def test_revoked_or_expired_token_is_invalid(self, revoked, expires_at):
        token = RefreshToken(
            user_id=5,
            token_hash="b" * 64,
            expires_at=expires_at,
            revoked=revoked,
        )

        assert token.is_valid() is False
