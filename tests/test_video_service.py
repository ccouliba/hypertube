import pytest
from unittest.mock import Mock

from app.services.video.models import ContentType, DownloadStatus
from app.core.errors.handlers import ServiceError

pytestmark = [pytest.mark.video, pytest.mark.integration]


class TestVideoPersistence:

    def test_create_movie_persists_expected_fields(
        self, movie_service, movie_data
    ):
        movie = movie_service.dao.create(**movie_data)
        assert movie.id is not None
        assert movie.content_type == ContentType.MOVIE
        assert movie.title == movie_data["title"]
        assert movie.download_status == DownloadStatus.NOT_DOWNLOADED

    def test_create_tv_show_persists_expected_fields(
        self, tvshow_service, tvshow_data
    ):
        tv_show = tvshow_service.dao.create(**tvshow_data)
        assert tv_show.id is not None
        assert tv_show.content_type == ContentType.TV_SHOW
        assert tv_show.title == tvshow_data["title"]

    def test_minimal_movie_uses_download_defaults(self, movie_service):
        movie = movie_service.dao.create(
            title="Minimal movie",
            year=2020,
            content_type=ContentType.MOVIE,
        )
        assert movie.to_dict()["download_status"] == "not_downloaded"
        assert movie.to_dict()["download_progress"] == 0.0


class TestVideoServiceRead:

    def test_get_statistics_delegates_to_dao(self, movie_service):
        expected = {
            "total": 3,
            "downloaded": 1,
            "downloading": 1,
            "not_downloaded": 1,
        }
        movie_service.dao.get_statistics = Mock(return_value=expected)
        assert movie_service.get_statistics() == expected
        movie_service.dao.get_statistics.assert_called_once_with()

    def test_get_movie_by_id(self, movie_service, created_movie):
        movie = movie_service.get_by_id(created_movie["id"])
        assert movie is not None
        assert movie.title == created_movie["title"]

    def test_get_movie_not_found(self, movie_service):
        assert movie_service.get_by_id(9999) is None

    def test_get_by_torrent_hash(self, movie_service, created_movie, movie_data):
        movie = movie_service.get_by_torrent_hash(
            movie_data["selected_torrent_hash"]
        )
        assert movie is not None
        assert movie.id == created_movie["id"]

    def test_get_all_empty(self, movie_service):
        assert movie_service.get_all() == []

    def test_get_all_returns_all_movies(self, movie_service, movie_data):
        for index in range(2):
            movie_service.dao.create(
                **{
                    **movie_data,
                    "title": f"Movie {index}",
                    "selected_torrent_hash": f"hash-{index}",
                }
            )
        movies = movie_service.get_all()
        assert len(movies) == 2
        assert {movie["title"] for movie in movies} == {"Movie 0", "Movie 1"}

    def test_get_tv_show_by_id(self, tvshow_service, created_tvshow):
        tv_show = tvshow_service.get_by_id(created_tvshow["id"])
        assert tv_show is not None
        assert tv_show.title == created_tvshow["title"]

    @pytest.mark.parametrize("video_id", [0, -1, 99999])
    def test_get_invalid_ids(self, movie_service, video_id):
        assert movie_service.get_by_id(video_id) is None


class TestVideoServiceUpdate:

    def test_update_basic_fields(self, movie_service, created_movie):
        updated = movie_service.update(
            created_movie["id"],
            {"title": "Updated movie", "rating": 9.0},
        )
        assert updated["title"] == "Updated movie"
        assert updated["rating"] == 9.0

    def test_update_download_status(self, movie_service, created_movie):
        updated = movie_service.update(
            created_movie["id"],
            {
                "download_status": DownloadStatus.DOWNLOADING,
                "download_progress": 50,
            },
        )
        assert updated["download_status"] == "downloading"
        assert updated["download_progress"] == 50

    def test_update_not_found(self, movie_service):
        assert movie_service.update(9999, {"title": "Missing"}) is None

    @pytest.mark.parametrize("status", [
        DownloadStatus.NOT_DOWNLOADED,
        DownloadStatus.DOWNLOADING,
        DownloadStatus.COMPLETED,
        DownloadStatus.PAUSED,
    ])
    def test_update_supported_download_statuses(
        self, movie_service, created_movie, status
    ):
        updated = movie_service.update(
            created_movie["id"],
            {"download_status": status},
        )
        assert updated["download_status"] == status.value

    def test_partial_update_preserves_other_fields(
        self, movie_service, created_movie
    ):
        updated = movie_service.update(
            created_movie["id"],
            {"rating": 10.0},
        )
        assert updated["rating"] == 10.0
        assert updated["year"] == created_movie["year"]


class TestVideoServiceDelete:

    def test_delete_movie(self, movie_service, created_movie):
        assert movie_service.delete(created_movie["id"]) is True
        assert movie_service.get_by_id(created_movie["id"]) is None

    def test_delete_not_found(self, movie_service):
        assert movie_service.delete(9999) is False

    def test_delete_tv_show(self, tvshow_service, created_tvshow):
        assert tvshow_service.delete(created_tvshow["id"]) is True


class TestVideoServiceStopDownload:

    def test_stop_removes_torrent_without_deleting_files(
        self, movie_service, created_movie
    ):
        torrent_manager = Mock()
        torrent_manager.remove_download.return_value = True
        movie_service.torrent_manager = torrent_manager

        assert movie_service.stop_download(created_movie["id"]) is True

        torrent_manager.remove_download.assert_called_once_with(
            created_movie["selected_torrent_hash"],
            delete_files=False,
        )
        assert movie_service.get_by_id(created_movie["id"]) is None

    def test_failed_torrent_removal_preserves_video_record(
        self, movie_service, created_movie
    ):
        torrent_manager = Mock()
        torrent_manager.remove_download.return_value = False
        movie_service.torrent_manager = torrent_manager

        with pytest.raises(ServiceError) as error:
            movie_service.stop_download(created_movie["id"])

        assert error.value.status_code == 503
        assert movie_service.get_by_id(created_movie["id"]) is not None


class TestVideoServiceQueries:

    def test_search_by_partial_title(self, movie_service, movie_data):
        movie_service.dao.create(**movie_data)
        movies = movie_service.dao.get_by_title("Inter")
        assert [movie.title for movie in movies] == [movie_data["title"]]

    def test_search_by_title_returns_no_matches(self, movie_service):
        assert movie_service.dao.get_by_title("not-a-real-title") == []


class TestVideoServiceStatusAndFiles:

    def test_downloading_video_can_be_paused_and_resumed(
        self, movie_service, created_movie
    ):
        movie_service.update_download_progress(
            created_movie["id"],
            25.0,
            DownloadStatus.DOWNLOADING,
        )
        torrent_manager = Mock()
        torrent_manager.pause_download.return_value = True
        torrent_manager.resume_download.return_value = True
        movie_service.torrent_manager = torrent_manager

        assert movie_service.pause_download(created_movie["id"])["success"] is True
        assert (
            movie_service.get_by_id(created_movie["id"]).download_status
            == DownloadStatus.PAUSED
        )
        assert movie_service.resume_download(created_movie["id"])["success"] is True
        assert (
            movie_service.get_by_id(created_movie["id"]).download_status
            == DownloadStatus.DOWNLOADING
        )

    def test_completed_download_cannot_return_to_an_active_state(
        self, movie_service, created_movie
    ):
        movie_service.complete_download(
            created_movie["id"],
            "/downloads/movie.mp4",
        )
        torrent_manager = Mock()
        movie_service.torrent_manager = torrent_manager

        with pytest.raises(ServiceError) as pause_error:
            movie_service.pause_download(created_movie["id"])
        with pytest.raises(ServiceError) as resume_error:
            movie_service.resume_download(created_movie["id"])

        assert pause_error.value.status_code == 409
        assert resume_error.value.status_code == 409
        torrent_manager.pause_download.assert_not_called()
        torrent_manager.resume_download.assert_not_called()
        assert (
            movie_service.get_by_id(created_movie["id"]).download_status
            == DownloadStatus.COMPLETED
        )

    def test_complete_download_updates_status_and_progress(
        self, movie_service, created_movie
    ):
        updated = movie_service.complete_download(
            created_movie["id"],
            "/downloads/movie.mp4",
        )
        assert updated.download_status == DownloadStatus.COMPLETED
        assert updated.download_progress == 100.0
        assert updated.file_path == "/downloads/movie.mp4"

    def test_update_file_path_and_torrent_hash(
        self, movie_service, created_movie
    ):
        updated = movie_service.update(
            created_movie["id"],
            {
                "selected_torrent_hash": "new-hash",
                "file_path": "/downloads/new/movie.mp4",
            },
        )
        assert updated["selected_torrent_hash"] == "new-hash"
        assert updated["file_path"] == "/downloads/new/movie.mp4"
