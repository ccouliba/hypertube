import pytest

from app.services.video.models import DownloadStatus

pytestmark = [pytest.mark.video, pytest.mark.api, pytest.mark.integration]


class TestVideoRoutesAuth:

    def test_get_without_auth(self, client):
        response = client.get("/api/video/")
        assert response.status_code == 401
        assert response.get_json()["status_code"] == 401

    def test_get_invalid_token(self, client, invalid_auth_headers):
        response = client.get("/api/video/", headers=invalid_auth_headers)
        assert response.status_code == 401
        assert response.get_json()["status_code"] == 401

    def test_get_valid_auth(self, client, auth_headers):
        response = client.get("/api/video/", headers=auth_headers)
        assert response.status_code == 200
        assert response.get_json()["videos"] == []

    def test_mutations_require_auth(self, client):
        patch_response = client.patch(
            "/api/video/1",
            query_string={"content_type": "movie"},
            json={"rating": 9.0},
        )
        delete_response = client.delete(
            "/api/video/1",
            query_string={"content_type": "movie"},
        )
        assert patch_response.status_code == 401
        assert delete_response.status_code == 401


class TestVideoRoutesGetAll:

    def test_all_empty(self, client, auth_headers):
        response = client.get(
            "/api/video/",
            query_string={"content_type": "all"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.get_json() == {
            "videos": [],
            "total": 0,
            "movies_count": 0,
            "tvshows_count": 0,
        }

    @pytest.mark.parametrize("content_type", ["all", "movie", "tv_show"])
    def test_filter_by_type(
        self, client, auth_headers, content_type, created_movie, created_tvshow
    ):
        response = client.get(
            "/api/video/",
            query_string={"content_type": content_type},
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.get_json()
        if content_type == "all":
            assert data["total"] == 2
            assert data["movies_count"] == 1
            assert data["tvshows_count"] == 1
            assert {video["content_type"] for video in data["videos"]} == {
                "movie",
                "tv_show",
            }
        else:
            assert data["content_type"] == content_type
            assert data["total"] == 1
            assert data["videos"][0]["id"] == (
                created_movie["id"] if content_type == "movie" else created_tvshow["id"]
            )

    def test_content_type_defaults_to_all(self, client, auth_headers):
        response = client.get("/api/video/", headers=auth_headers)
        assert response.status_code == 200
        assert response.get_json()["movies_count"] == 0
        assert response.get_json()["tvshows_count"] == 0

    def test_invalid_type_returns_validation_error(self, client, auth_headers):
        response = client.get(
            "/api/video/",
            query_string={"content_type": "invalid"},
            headers=auth_headers,
        )
        assert response.status_code == 422
        assert response.get_json()["status_code"] == 422


class TestVideoRoutesGetById:

    def test_get_by_id(self, client, auth_headers, created_movie):
        response = client.get(
            f"/api/video/{created_movie['id']}",
            query_string={"content_type": "movie"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.get_json()["id"] == created_movie["id"]
        assert response.get_json()["title"] == created_movie["title"]
        assert response.get_json()["content_type"] == "movie"

    def test_not_found(self, client, auth_headers):
        response = client.get(
            "/api/video/9999",
            query_string={"content_type": "movie"},
            headers=auth_headers,
        )
        assert response.status_code == 404
        assert response.get_json()["status_code"] == 404

    def test_missing_content_type_returns_validation_error(
        self, client, auth_headers
    ):
        response = client.get("/api/video/1", headers=auth_headers)
        assert response.status_code == 422
        assert response.get_json()["status_code"] == 422

    @pytest.mark.parametrize("video_id", [0, -1, 99999, "invalid"])
    def test_invalid_ids_return_not_found(self, client, auth_headers, video_id):
        response = client.get(
            f"/api/video/{video_id}",
            query_string={"content_type": "movie"},
            headers=auth_headers,
        )
        assert response.status_code == 404
        assert response.get_json()["status_code"] == 404


class TestVideoRoutesUpdate:

    def test_update_rating(self, client, auth_headers, created_movie):
        response = client.patch(
            f"/api/video/{created_movie['id']}",
            query_string={"content_type": "movie"},
            json={"rating": 9.5},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.get_json()["rating"] == 9.5

    @pytest.mark.parametrize("field,value", [
        ("title", "Updated title"),
        ("year", 2020),
        ("rating", 9.5),
        ("genres", ["Drama"]),
        ("synopsis", "Updated synopsis"),
    ])
    def test_update_supported_fields(
        self, client, auth_headers, created_movie, field, value
    ):
        response = client.patch(
            f"/api/video/{created_movie['id']}",
            query_string={"content_type": "movie"},
            json={field: value},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.get_json()[field] == value

    def test_empty_title_returns_validation_error(
        self, client, auth_headers, created_movie
    ):
        response = client.patch(
            f"/api/video/{created_movie['id']}",
            query_string={"content_type": "movie"},
            json={"title": ""},
            headers=auth_headers,
        )
        assert response.status_code == 422
        assert response.get_json()["status_code"] == 422

    def test_not_found(self, client, auth_headers):
        response = client.patch(
            "/api/video/9999",
            query_string={"content_type": "movie"},
            json={"rating": 9.0},
            headers=auth_headers,
        )
        assert response.status_code == 404
        assert response.get_json()["status_code"] == 404

    def test_empty_patch_leaves_video_unchanged(
        self, client, auth_headers, created_movie
    ):
        response = client.patch(
            f"/api/video/{created_movie['id']}",
            query_string={"content_type": "movie"},
            json={},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.get_json()["title"] == created_movie["title"]
        assert response.get_json()["rating"] == created_movie["rating"]


class TestVideoRoutesDownloadValidation:

    @pytest.mark.parametrize("torrent_url", ["", None])
    def test_download_requires_nonempty_torrent_url(
        self, client, auth_headers, torrent_url
    ):
        response = client.post(
            "/api/video/downloads",
            query_string={"content_type": "movie"},
            json={
                "title": "Test movie",
                "torrent_hash": "test-hash",
                "torrent_url": torrent_url,
            },
            headers=auth_headers,
        )
        assert response.status_code == 422
        assert response.get_json()["status_code"] == 422


class TestDownloadResources:

    @pytest.mark.parametrize(
        ("method", "path"),
        [
            ("GET", "/api/video/active-downloads"),
            ("POST", "/api/video/download"),
            ("GET", "/api/video/42/status"),
            ("POST", "/api/video/42/pause"),
            ("POST", "/api/video/42/resume"),
        ],
    )
    def test_legacy_download_routes_are_removed(
        self, client, auth_headers, method, path
    ):
        response = client.open(path, method=method, headers=auth_headers)

        assert response.status_code == 404

    def test_create_returns_download_resource_location(
        self, client, auth_headers, monkeypatch
    ):
        monkeypatch.setattr(
            "app.api.video.movie_service.start_download",
            lambda body: {
                "video_id": 42,
                "task_id": "task-42",
                "video": {
                    "id": 42,
                    "title": body["title"],
                    "content_type": "movie",
                    "download_status": "downloading",
                    "download_progress": 0.0,
                    "torrents": [{"hash": "hash-42", "url": "magnet:?xt=test"}],
                },
            },
        )

        response = client.post(
            "/api/video/downloads",
            query_string={"content_type": "movie"},
            json={
                "title": "Resource movie",
                "torrent_hash": "hash-42",
                "torrent_url": "magnet:?xt=test",
            },
            headers=auth_headers,
        )

        assert response.status_code == 201
        assert response.headers["Location"] == (
            "/api/video/downloads/42?content_type=movie"
        )
        assert response.get_json()["id"] == 42
        assert response.get_json()["status"] == "downloading"
        assert response.get_json()["task_id"] == "task-42"

    def test_patch_and_get_download_resource(
        self, client, auth_headers, created_movie, movie_service, monkeypatch
    ):
        movie_service.update_download_progress(
            created_movie["id"],
            25.0,
            DownloadStatus.DOWNLOADING,
        )
        monkeypatch.setattr(
            "app.api.video.movie_service.torrent_manager.pause_download",
            lambda torrent_hash: True,
        )
        url = f"/api/video/downloads/{created_movie['id']}"

        response = client.patch(
            url,
            query_string={"content_type": "movie"},
            json={"status": "paused"},
            headers=auth_headers,
        )

        assert response.status_code == 200
        assert response.get_json()["status"] == "paused"

        response = client.get(
            url,
            query_string={"content_type": "movie"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.get_json()["video"]["id"] == created_movie["id"]
        assert response.get_json()["status"] == "paused"

        response = client.get("/api/video/downloads", headers=auth_headers)
        assert response.status_code == 200
        assert response.get_json()["downloads"][0]["id"] == created_movie["id"]

    def test_patch_cannot_pause_a_not_downloaded_video(
        self, client, auth_headers, created_movie, monkeypatch
    ):
        monkeypatch.setattr(
            "app.api.video.movie_service.torrent_manager.pause_download",
            lambda torrent_hash: pytest.fail(
                "qBittorrent should not be called for a non-active download"
            ),
        )
        response = client.patch(
            f"/api/video/downloads/{created_movie['id']}",
            query_string={"content_type": "movie"},
            json={"status": "paused"},
            headers=auth_headers,
        )

        assert response.status_code == 409
        assert response.get_json()["status_code"] == 409

    def test_patch_rejects_non_state_fields(
        self, client, auth_headers
    ):
        response = client.patch(
            "/api/video/downloads/42",
            query_string={"content_type": "movie"},
            json={"status": "completed"},
            headers=auth_headers,
        )

        assert response.status_code == 422

    def test_patch_reports_torrent_service_failure(
        self, client, auth_headers, monkeypatch
    ):
        monkeypatch.setattr(
            "app.api.video.movie_service.pause_download",
            lambda video_id: {"message": "Failed to pause", "success": False},
        )

        response = client.patch(
            "/api/video/downloads/42",
            query_string={"content_type": "movie"},
            json={"status": "paused"},
            headers=auth_headers,
        )

        assert response.status_code == 503

    def test_cancel_removes_torrent_and_resource(
        self, client, auth_headers, created_movie, monkeypatch
    ):
        calls = []

        def remove_download(torrent_hash, delete_files):
            calls.append((torrent_hash, delete_files))
            return True

        monkeypatch.setattr(
            "app.api.video.movie_service.torrent_manager.remove_download",
            remove_download,
        )

        response = client.delete(
            f"/api/video/downloads/{created_movie['id']}",
            query_string={"content_type": "movie"},
            headers=auth_headers,
        )

        assert response.status_code == 204
        assert calls == [(created_movie["selected_torrent_hash"], False)]
        assert client.get(
            f"/api/video/{created_movie['id']}?content_type=movie",
            headers=auth_headers,
        ).status_code == 404


class TestVideoRoutesDelete:

    def test_delete_success(
        self, client, auth_headers, movie_service, created_movie
    ):
        response = client.delete(
            f"/api/video/{created_movie['id']}",
            query_string={"content_type": "movie"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.get_json() == {"message": "Video deleted successfully"}
        assert movie_service.get_by_id(created_movie["id"]) is None

    def test_not_found(self, client, auth_headers):
        response = client.delete(
            "/api/video/9999",
            query_string={"content_type": "movie"},
            headers=auth_headers,
        )
        assert response.status_code == 404
        assert response.get_json()["status_code"] == 404

    def test_delete_same_video_twice(self, client, auth_headers, created_movie):
        url = f"/api/video/{created_movie['id']}?content_type=movie"
        first_response = client.delete(url, headers=auth_headers)
        second_response = client.delete(url, headers=auth_headers)
        assert first_response.status_code == 200
        assert second_response.status_code == 404
