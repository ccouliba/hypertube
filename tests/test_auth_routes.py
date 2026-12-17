from datetime import timedelta
import os

import pytest

import pytest

from app.core.security.jwt_gen import decode_token, generate_token

pytestmark = [pytest.mark.auth, pytest.mark.api, pytest.mark.integration]


class TestAuthRoutesRegister:

    def test_register_success(self, client, user_data):
        response = client.post("/api/auth/register", json=user_data, content_type="application/json")
        assert response.status_code == 201
        data = response.get_json()
        assert data["message"] == "User registered successfully"
        assert data["user"]["username"] == user_data["username"]

    def test_register_duplicate_username(self, client, test_user, user_data):
        duplicate = user_data.copy()
        duplicate["username"] = test_user.username
        duplicate["email"] = "different@example.com"
        response = client.post("/api/auth/register", json=duplicate, content_type="application/json")
        assert response.status_code == 409

    def test_register_duplicate_email(self, client, test_user, user_data):
        duplicate = user_data.copy()
        duplicate["username"] = "newusername"
        duplicate["email"] = test_user.email
        response = client.post("/api/auth/register", json=duplicate, content_type="application/json")
        assert response.status_code == 409

    @pytest.mark.parametrize("field,value", [
        ("firstname", ""), ("lastname", ""), ("username", ""),
        ("email", ""), ("password", ""), ("email", "invalid-email"),
    ])
    def test_register_invalid_data(self, client, user_data, field, value):
        invalid_data = user_data.copy()
        invalid_data[field] = value
        response = client.post("/api/auth/register", json=invalid_data, content_type="application/json")
        assert response.status_code == 422
        assert response.get_json()["status_code"] == 422


class TestAuthRoutesLogin:

    def test_login_success(self, client, test_user):
        response = client.post(
            "/api/auth/login",
            json={"username": test_user.username, "password": test_user._test_password},
            content_type="application/json"
        )
        assert response.status_code == 200
        data = response.get_json()
        assert data["message"] == "Login successful"
        assert "access_token" in data
        assert "raw_refresh_token" not in data
        assert data["user"]["username"] == test_user.username
        assert data["user"]["email"] == test_user.email
        refresh_cookie = response.headers["Set-Cookie"]
        assert "refresh_token=" in refresh_cookie
        assert "HttpOnly" in refresh_cookie
        assert "Path=/api/auth" in refresh_cookie

    def test_login_invalid_username(self, client):
        response = client.post(
            "/api/auth/login",
            json={"username": "nonexistent", "password": "Pass123!"},
            content_type="application/json"
        )
        assert response.status_code == 401

    def test_login_invalid_password(self, client, test_user):
        response = client.post(
            "/api/auth/login",
            json={"username": test_user.username, "password": "Wrong123!"},
            content_type="application/json"
        )
        assert response.status_code == 401

    @pytest.mark.parametrize("username,password", [
        ("", ""), ("user", ""), ("", "password"),
    ])
    def test_login_empty_credentials(self, client, username, password):
        response = client.post(
            "/api/auth/login",
            json={"username": username, "password": password},
            content_type="application/json"
        )
        assert response.status_code == 422
        assert response.get_json()["status_code"] == 422


class TestAuthRoutesRefresh:

    def test_refresh_rotates_refresh_cookie(self, client, test_user):
        client.post(
            "/api/auth/login",
            json={
                "username": test_user.username,
                "password": test_user._test_password,
            },
        )
        old_refresh_cookie = client.get_cookie(
            "refresh_token",
            path="/api/auth",
        )
        response = client.post("/api/auth/refresh")
        new_refresh_cookie = client.get_cookie(
            "refresh_token",
            path="/api/auth",
        )
        assert response.status_code == 200
        assert response.get_json()["access_token"]
        assert "raw_refresh_token" not in response.get_json()
        assert old_refresh_cookie is not None
        assert new_refresh_cookie is not None
        assert new_refresh_cookie.value != old_refresh_cookie.value

    def test_refresh_without_cookie_is_unauthorized(self, client):
        response = client.post("/api/auth/refresh")
        assert response.status_code == 401
        assert response.get_json()["error"] == "Unauthorized"
        assert response.get_json()["status_code"] == 401


class TestAuthRoutesLogout:

    def test_logout_revokes_refresh_cookie(self, client, test_user):
        client.post(
            "/api/auth/login",
            json={
                "username": test_user.username,
                "password": test_user._test_password,
            },
        )
        refresh_cookie = client.get_cookie(
            "refresh_token",
            path="/api/auth",
        )
        response = client.post("/api/auth/logout")
        assert response.status_code == 200
        assert response.get_json() == {"message": "Logged out successfully"}
        assert refresh_cookie is not None
        assert "Max-Age=0" in response.headers["Set-Cookie"]
        client.set_cookie("refresh_token", refresh_cookie.value, path="/api/auth")
        refresh_response = client.post("/api/auth/refresh")
        assert refresh_response.status_code == 401


class TestAuthRoutesGetUsers:

    def test_get_user_by_id_success(self, client, test_user, auth_headers):
        response = client.get(f"/api/auth/users/{test_user.id}", headers=auth_headers)
        assert response.status_code == 200
        assert response.get_json() == {
            "username": test_user.username,
            "email": test_user.email,
            "firstname": test_user.firstname,
            "lastname": test_user.lastname,
            "language": "en",
            "profile_picture": "http://localhost/static/profile_pictures/default.png",
        }

    def test_get_user_by_id_not_found(self, client, auth_headers):
        response = client.get("/api/auth/users/9999", headers=auth_headers)
        assert response.status_code == 404
        assert response.get_json()["status_code"] == 404

    def test_get_user_by_id_without_auth(self, client, test_user):
        response = client.get(f"/api/auth/users/{test_user.id}")
        assert response.status_code == 401


class TestAuthRoutesAuthorization:

    @pytest.mark.parametrize(
        "authorization",
        ["Basic abc.def.ghi", "Bearer", "Bearer one two"],
    )
    def test_malformed_authorization_header_is_rejected(
        self, client, authorization
    ):
        response = client.get(
            "/api/auth/users/1",
            headers={"Authorization": authorization},
        )
        assert response.status_code == 401
        assert response.get_json()["error"] == (
            "Invalid authorization header format"
        )

    def test_expired_access_token_is_rejected(self, client, test_user):
        token = generate_token(
            {"user_id": test_user.id, "username": test_user.username},
            timedelta(seconds=-1),
            os.environ["JWT_SECRET_KEY"],
        )
        response = client.get(
            f"/api/auth/users/{test_user.id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 401
        assert response.get_json()["error"] == "Token has expired"

    def test_missing_jwt_secret_is_reported(self, client, monkeypatch):
        monkeypatch.delenv("JWT_SECRET_KEY")
        response = client.get(
            "/api/auth/users/1",
            headers={"Authorization": "Bearer token"},
        )
        assert response.status_code == 500
        assert response.get_json()["error"] == (
            "JWT_SECRET_KEY environment variable is not set"
        )


class TestAuthRoutesStreamToken:

    def test_issue_stream_token_sets_scoped_httponly_cookie(
        self, client, valid_jwt_token, test_user
    ):
        response = client.post(
            "/api/auth/stream-token",
            headers={"Authorization": f"Bearer {valid_jwt_token}"},
        )
        assert response.status_code == 200
        assert response.get_json() == {"message": "Stream token issued"}
        cookie = client.get_cookie("stream_token", path="/api/video")
        assert cookie is not None
        assert cookie.http_only is True
        assert cookie.same_site == "Strict"
        assert cookie.max_age == 3600
        payload = decode_token(cookie.value)
        assert payload["user_id"] == test_user.id
        assert payload["username"] == test_user.username

    def test_stream_token_reports_missing_secret(
        self, client, valid_jwt_token, monkeypatch
    ):
        secret = os.environ["JWT_SECRET_KEY"]
        getenv_calls = 0

        def getenv(key, default=None):
            nonlocal getenv_calls
            if key == "JWT_SECRET_KEY":
                getenv_calls += 1
                return secret if getenv_calls == 1 else None
            return default

        monkeypatch.setattr(os, "getenv", getenv)
        response = client.post(
            "/api/auth/stream-token",
            headers={"Authorization": f"Bearer {valid_jwt_token}"},
        )
        assert response.status_code == 500
        assert response.get_json()["error"] == "JWT_SECRET_KEY is not set"


class TestAuthRoutesDeleteUser:

    def test_delete_user_success(self, client, test_user, auth_headers):
        response = client.delete(f"/api/auth/users/{test_user.id}", headers=auth_headers)
        assert response.status_code == 200
        assert response.get_json() == {"message": "User deleted successfully"}

    def test_delete_user_not_found(self, client, auth_headers):
        response = client.delete("/api/auth/users/9999", headers=auth_headers)
        assert response.status_code == 404

    def test_delete_user_without_auth(self, client, test_user):
        response = client.delete(f"/api/auth/users/{test_user.id}")
        assert response.status_code == 401
