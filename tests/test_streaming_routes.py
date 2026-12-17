from datetime import timedelta
import os
from unittest.mock import Mock

import pytest
from flask import Response

import app.api.video as video_api
from app.core.security.jwt_gen import generate_token
from app.services.streaming import service as streaming_service


pytestmark = [pytest.mark.streaming, pytest.mark.api, pytest.mark.integration]


def _stream_url(video_id=7):
    return f"/api/video/{video_id}/stream?content_type=movie"


class TestStreamingRouteAuth:

    def test_stream_requires_cookie(self, client):
        response = client.get(_stream_url())

        assert response.status_code == 401
        assert response.get_json()["status_code"] == 401

    def test_invalid_stream_cookie_is_rejected(self, client):
        client.set_cookie("stream_token", "not-a-jwt")

        response = client.get(_stream_url())

        assert response.status_code == 401
        assert response.get_json()["status_code"] == 401

    def test_expired_stream_cookie_is_rejected(self, client, test_user):
        expired_token = generate_token(
            {"user_id": test_user.id, "username": test_user.username},
            timedelta(seconds=-1),
            os.environ["JWT_SECRET_KEY"],
        )
        client.set_cookie("stream_token", expired_token)

        response = client.get(_stream_url())

        assert response.status_code == 401
        assert response.get_json()["status_code"] == 401


class TestStreamingRoute:

    def test_flask_fallback_forwards_range_header(
        self, client, valid_jwt_token, monkeypatch
    ):
        service = Mock()
        service.get_file_path_for_streaming.return_value = "/downloads/movie.mp4"
        service.stream_video.return_value = Response(
            b"video-segment",
            status=206,
            mimetype="video/mp4",
        )
        monkeypatch.setattr(video_api, "movie_service", service)
        monkeypatch.setattr(video_api, "_USE_NGINX", False)
        client.set_cookie("stream_token", valid_jwt_token)

        response = client.get(_stream_url(), headers={"Range": "bytes=10-22"})

        assert response.status_code == 206
        assert response.data == b"video-segment"
        service.get_file_path_for_streaming.assert_called_once_with(7)
        service.stream_video.assert_called_once_with(7, "bytes=10-22")

    def test_nginx_serves_native_file_using_internal_redirect(
        self, client, valid_jwt_token, tmp_path, monkeypatch
    ):
        video_path = tmp_path / "movie.mp4"
        video_path.write_bytes(b"video")
        service = Mock()
        service.get_file_path_for_streaming.return_value = str(video_path)
        monkeypatch.setattr(video_api, "movie_service", service)
        monkeypatch.setattr(video_api, "_USE_NGINX", True)
        monkeypatch.setattr(video_api, "_DOWNLOADS_ROOT", str(tmp_path))
        monkeypatch.setattr(streaming_service, "DOWNLOADS_ROOT", tmp_path)
        client.set_cookie("stream_token", valid_jwt_token)

        response = client.get(_stream_url())

        assert response.status_code == 200
        assert response.headers["X-Accel-Redirect"] == (
            f"/internal-downloads/{video_path.name}"
        )
        assert response.data == b""
        service.stream_video.assert_not_called()

    def test_nginx_redirect_rejects_path_outside_downloads_root(
        self, client, valid_jwt_token, tmp_path, monkeypatch
    ):
        service = Mock()
        service.get_file_path_for_streaming.return_value = str(
            tmp_path.parent / "outside.mp4"
        )
        monkeypatch.setattr(video_api, "movie_service", service)
        monkeypatch.setattr(video_api, "_USE_NGINX", True)
        monkeypatch.setattr(video_api, "_DOWNLOADS_ROOT", str(tmp_path))
        monkeypatch.setattr(streaming_service, "DOWNLOADS_ROOT", tmp_path)
        client.set_cookie("stream_token", valid_jwt_token)

        response = client.get(_stream_url())

        assert response.status_code == 500
        assert response.get_json()["status_code"] == 500
        assert "X-Accel-Redirect" not in response.headers
        service.stream_video.assert_not_called()

    def test_nginx_falls_back_to_flask_for_non_native_files(
        self, client, valid_jwt_token, monkeypatch
    ):
        service = Mock()
        service.get_file_path_for_streaming.return_value = "/downloads/movie.mkv"
        service.stream_video.return_value = Response(
            b"remuxed-video",
            mimetype="video/mp4",
        )
        monkeypatch.setattr(video_api, "movie_service", service)
        monkeypatch.setattr(video_api, "_USE_NGINX", True)
        monkeypatch.setattr(video_api, "_DOWNLOADS_ROOT", "/downloads")
        client.set_cookie("stream_token", valid_jwt_token)

        response = client.get(_stream_url())

        assert response.status_code == 200
        assert response.data == b"remuxed-video"
        service.stream_video.assert_called_once_with(7, None)
