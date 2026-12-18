import importlib
from datetime import datetime
from unittest.mock import Mock
import pytest
from sqlalchemy.exc import SQLAlchemyError
from app.core.errors.handlers import DatabaseError, ServiceError
from app.db.session import db
from app.services.video.models import ContentType, DownloadStatus

pytestmark = [pytest.mark.video, pytest.mark.unit]
video_dao_module = importlib.import_module("app.services.video.dao")


@pytest.fixture
def failing_commit(monkeypatch):
    session = db.session()
    commit = Mock(side_effect=SQLAlchemyError("simulated database failure"))
    rollback = Mock()
    monkeypatch.setattr(session, "commit", commit)
    monkeypatch.setattr(session, "rollback", rollback)
    return commit, rollback


class TestVideoDAOQueries:

    def test_batch_queries_return_matching_videos(
        self, movie_service, movie_data
    ):
        first = movie_service.dao.create(
            **{
                **movie_data,
                "title": "The Matrix",
                "selected_torrent_hash": "matrix-hash",
            }
        )
        second = movie_service.dao.create(
            **{
                **movie_data,
                "title": "Interstellar",
                "selected_torrent_hash": "interstellar-hash",
            }
        )
        by_hash = movie_service.dao.get_by_torrent_hashes(
            ["interstellar-hash", "missing-hash"]
        )
        by_title = movie_service.dao.get_by_titles(["", "Matrix", "stellar"])
        assert [video.id for video in by_hash] == [second.id]
        assert {video.id for video in by_title} == {first.id, second.id}

    @pytest.mark.parametrize(
        ("service_method", "dao_method", "argument"),
        [
            ("get_by_torrent_hashes", "get_by_torrent_hashes", ["hash"]),
            ("get_by_title", "get_by_title", "title"),
            ("get_by_titles", "get_by_titles", ["title"]),
        ],
    )
    def test_video_service_lookup_converts_database_errors(
        self, movie_service, monkeypatch, service_method, dao_method, argument
    ):
        monkeypatch.setattr(
            movie_service.dao,
            dao_method,
            Mock(side_effect=DatabaseError("database failure")),
        )

        with pytest.raises(ServiceError) as exc:
            getattr(movie_service, service_method)(argument)

        assert exc.value.status_code == 500

    def test_batch_queries_return_empty_for_empty_inputs(self, movie_service):
        assert movie_service.dao.get_by_torrent_hashes([]) == []
        assert movie_service.dao.get_by_titles(["", ""]) == []

    def test_downloaded_and_active_queries_filter_by_status(
        self, movie_service, movie_data
    ):
        statuses = {
            "completed": DownloadStatus.COMPLETED,
            "downloading": DownloadStatus.DOWNLOADING,
            "paused": DownloadStatus.PAUSED,
            "error": DownloadStatus.ERROR,
            "not-downloaded": DownloadStatus.NOT_DOWNLOADED,
        }
        videos = {
            name: movie_service.dao.create(
                **{
                    **movie_data,
                    "title": f"Status {name}",
                    "selected_torrent_hash": f"hash-{name}",
                    "download_status": status,
                }
            )
            for name, status in statuses.items()
        }
        downloaded = movie_service.dao.get_downloaded()
        active = movie_service.dao.get_active_downloads()
        assert [video.id for video in downloaded] == [videos["completed"].id]
        assert {video.id for video in active} == {
            videos["downloading"].id,
            videos["paused"].id,
            videos["error"].id,
        }

    def test_statistics_are_computed_by_the_dao(
        self, movie_service, movie_data
    ):
        movie_service.dao.create(
            **{
                **movie_data,
                "title": "Downloaded movie",
                "selected_torrent_hash": "downloaded-hash",
                "download_status": DownloadStatus.COMPLETED,
            }
        )
        movie_service.dao.create(
            **{
                **movie_data,
                "title": "Downloading movie",
                "selected_torrent_hash": "downloading-hash",
                "download_status": DownloadStatus.DOWNLOADING,
            }
        )
        assert movie_service.dao.get_statistics() == {
            "total": 2,
            "downloaded": 1,
            "downloading": 1,
            "not_downloaded": 0,
        }

    def test_update_ignores_unknown_attribute(
        self, movie_service, created_movie
    ):
        video = movie_service.get_by_id(created_movie["id"])
        updated = movie_service.dao.update(
            video,
            rating=9.0,
            unsupported_attribute="ignored",
        )
        assert updated.rating == 9.0
        assert not hasattr(updated, "unsupported_attribute")


class TestVideoDAOCleanup:

    def test_cleanup_deletes_expired_record_and_its_file(
        self, movie_service, movie_data, tmp_path
    ):
        expired_file = tmp_path / "expired.mp4"
        expired_file.write_bytes(b"video")
        recent_file = tmp_path / "recent.mp4"
        recent_file.write_bytes(b"video")
        expired = movie_service.dao.create(
            **{
                **movie_data,
                "title": "Expired movie",
                "selected_torrent_hash": "expired-hash",
                "file_path": str(expired_file),
                "last_watched": None,
            }
        )
        recent = movie_service.dao.create(
            **{
                **movie_data,
                "title": "Recently watched movie",
                "selected_torrent_hash": "recent-hash",
                "file_path": str(recent_file),
                "last_watched": datetime.utcnow(),
            }
        )
        deleted_count = movie_service.dao.cleanup_old_videos(days=30)
        assert deleted_count == 1
        assert movie_service.get_by_id(expired.id) is None
        assert movie_service.get_by_id(recent.id) is not None
        assert not expired_file.exists()
        assert recent_file.exists()

    def test_file_removal_error_is_logged_but_record_is_deleted(
        self, movie_service, movie_data, tmp_path, monkeypatch, caplog
    ):
        video_file = tmp_path / "locked.mp4"
        video_file.write_bytes(b"video")
        video = movie_service.dao.create(
            **{
                **movie_data,
                "title": "Locked file movie",
                "selected_torrent_hash": "locked-hash",
                "file_path": str(video_file),
                "last_watched": None,
            }
        )
        remove = Mock(side_effect=OSError("file is locked"))
        monkeypatch.setattr(video_dao_module.os, "remove", remove)
        deleted_count = movie_service.dao.cleanup_old_videos(days=30)
        assert deleted_count == 1
        assert movie_service.get_by_id(video.id) is None
        assert video_file.exists()
        assert "could not delete file" in caplog.text
        remove.assert_called_once_with(str(video_file))


class TestVideoDAOCommitFailures:

    def test_create_rolls_back_and_reports_database_error(
        self, movie_service, movie_data, failing_commit
    ):
        with pytest.raises(DatabaseError):
            movie_service.dao.create(**movie_data)
        commit, rollback = failing_commit
        commit.assert_called_once_with()
        rollback.assert_called_once_with()

    def test_update_rolls_back_and_reports_database_error(
        self, movie_service, created_movie, failing_commit
    ):
        video = movie_service.get_by_id(created_movie["id"])
        with pytest.raises(DatabaseError):
            movie_service.dao.update(video, rating=9.0)
        commit, rollback = failing_commit
        commit.assert_called_once_with()
        rollback.assert_called_once_with()

    def test_delete_rolls_back_and_reports_database_error(
        self, movie_service, created_movie, failing_commit
    ):
        video = movie_service.get_by_id(created_movie["id"])
        with pytest.raises(DatabaseError):
            movie_service.dao.delete(video)
        commit, rollback = failing_commit
        commit.assert_called_once_with()
        rollback.assert_called_once_with()

    def test_cleanup_rolls_back_and_reports_database_error(
        self, movie_service, created_movie, failing_commit
    ):
        with pytest.raises(DatabaseError):
            movie_service.dao.cleanup_old_videos()
        commit, rollback = failing_commit
        commit.assert_called_once_with()
        rollback.assert_called_once_with()


class TestVideoModelSerialization:

    def test_to_dict_formats_completed_video(self, movie_service, created_movie):
        video = movie_service.get_by_id(created_movie["id"])
        video.download_status = DownloadStatus.COMPLETED
        result = video.to_dict()
        assert result["download_status"] == "completed"
        assert result["downloaded"] is True
        assert result["content_type"] == ContentType.MOVIE.value
        assert result["created_at"] is not None
        assert result["last_watched"] is None

    def test_to_dict_uses_fallbacks_for_unset_optional_values(
        self, movie_service, created_movie
    ):
        video = movie_service.get_by_id(created_movie["id"])
        video.download_status = None
        video.content_type = None
        video.created_at = None
        video.last_watched = None
        result = video.to_dict()
        assert result["download_status"] == "not_downloaded"
        assert result["downloaded"] is False
        assert result["content_type"] is None
        assert result["created_at"] is None
        assert result["last_watched"] is None
