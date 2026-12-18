import logging
from types import SimpleNamespace

import pytest

from app.services.torrent.service import DOWNLOAD_DIR, TorrentService

pytestmark = [pytest.mark.torrent, pytest.mark.unit]


def _torrent(
    *,
    progress: float = 0.5,
    state: str = "downloading",
    torrent_hash: str = "test-hash",
    save_path: str = "/downloads",
) -> SimpleNamespace:
    return SimpleNamespace(
        hash=torrent_hash,
        name="Example torrent",
        progress=progress,
        dlspeed=1_000_000,
        upspeed=500_000,
        num_leechs=10,
        num_seeds=20,
        state=state,
        save_path=save_path,
        downloaded=500_000_000,
        size=1_000_000_000,
    )


class TestTorrentServiceInit:

    def test_authenticates_and_checks_client(
        self, torrent_service, mock_qbittorrent
    ):
        mock_qbittorrent.auth_log_in.assert_called_once_with()
        mock_qbittorrent.app_version.assert_called_once_with()
        assert torrent_service.qb is mock_qbittorrent

    def test_sends_configured_host_header(self, mocker):
        client = mocker.patch("app.services.torrent.service.Client")

        TorrentService()

        assert client.call_args.kwargs["EXTRA_HEADERS"] == {
            "Host": "localhost:8080",
        }

    def test_logs_initial_connection_failure_with_traceback(
        self, mocker, caplog
    ):
        client = mocker.patch("app.services.torrent.service.Client")
        client.return_value.auth_log_in.side_effect = RuntimeError()
        with caplog.at_level(logging.WARNING):
            TorrentService()
        assert "TorrentService: initial connection failed" in caplog.text
        assert "RuntimeError" in caplog.text
        assert "Traceback" in caplog.text


class TestTorrentServiceStartDownload:

    def test_starts_magnet_and_uses_configured_download_path(
        self, torrent_service, mock_qbittorrent
    ):
        result = torrent_service.start_download(
            "magnet:?xt=urn:btih:test-hash",
            "test-hash",
        )
        assert result == {
            "status": "started",
            "torrent_hash": "test-hash",
            "save_path": DOWNLOAD_DIR,
        }
        mock_qbittorrent.torrents_add.assert_called_once_with(
            urls="magnet:?xt=urn:btih:test-hash",
            save_path=DOWNLOAD_DIR,
            is_sequential_download=True,
            is_first_last_piece_priority=True,
        )

    def test_can_start_without_hash(self, torrent_service, mock_qbittorrent):
        result = torrent_service.start_download(
            "https://example.test/movie.torrent"
        )
        assert result["status"] == "started"
        assert result["torrent_hash"] is None
        mock_qbittorrent.torrents_info.assert_not_called()
        mock_qbittorrent.torrents_add.assert_called_once()

    @pytest.mark.parametrize("torrent_url", [
        "magnet:?xt=urn:btih:abc123",
        "https://example.test/file.torrent",
    ])
    def test_forwards_supported_url_forms(
        self, torrent_service, mock_qbittorrent, torrent_url
    ):
        torrent_service.start_download(torrent_url)
        assert mock_qbittorrent.torrents_add.call_args.kwargs["urls"] == torrent_url

    def test_existing_torrent_is_not_added_twice(
        self, torrent_service, mock_qbittorrent
    ):
        mock_qbittorrent.torrents_info.return_value = [
            SimpleNamespace(state="downloading")
        ]
        result = torrent_service.start_download(
            "magnet:?xt=urn:btih:test-hash",
            "test-hash",
        )
        assert result["status"] == "started"
        mock_qbittorrent.torrents_add.assert_not_called()

    def test_failed_existing_torrent_is_removed_before_retry(
        self, torrent_service, mock_qbittorrent
    ):
        mock_qbittorrent.torrents_info.return_value = [
            SimpleNamespace(state="error")
        ]
        torrent_service.start_download(
            "magnet:?xt=urn:btih:test-hash",
            "test-hash",
        )
        mock_qbittorrent.torrents_delete.assert_called_once_with(
            torrent_hashes=["test-hash"],
            delete_files=False,
        )
        mock_qbittorrent.torrents_add.assert_called_once()

    def test_qbittorrent_error_is_propagated(
        self, torrent_service, mock_qbittorrent
    ):
        mock_qbittorrent.torrents_add.side_effect = RuntimeError("client error")
        with pytest.raises(RuntimeError, match="client error"):
            torrent_service.start_download("magnet:?xt=urn:btih:test-hash")


class TestTorrentServiceGetStatus:

    def test_returns_normalized_torrent_status(
        self, torrent_service, mock_qbittorrent
    ):
        mock_qbittorrent.torrents_info.return_value = [_torrent(progress=0.5)]
        status = torrent_service.get_download_status("test-hash")
        assert status == {
            "torrent_hash": "test-hash",
            "name": "Example torrent",
            "progress": 50.0,
            "download_rate": 1_000_000,
            "upload_rate": 500_000,
            "num_peers": 10,
            "num_seeds": 20,
            "state": "downloading",
            "save_path": "/downloads",
            "total_done": 500_000_000,
            "total_wanted": 1_000_000_000,
            "is_finished": False,
            "is_seeding": False,
        }
        mock_qbittorrent.torrents_info.assert_called_once_with(
            torrent_hashes=["test-hash"]
        )

    @pytest.mark.parametrize("progress,expected_percent,finished", [
        (0.0, 0.0, False),
        (0.25, 25.0, False),
        (0.5, 50.0, False),
        (0.75, 75.0, False),
        (1.0, 100.0, True),
    ])
    def test_converts_progress_to_percent(
        self,
        torrent_service,
        mock_qbittorrent,
        progress,
        expected_percent,
        finished,
    ):
        mock_qbittorrent.torrents_info.return_value = [
            _torrent(progress=progress)
        ]
        status = torrent_service.get_download_status("test-hash")
        assert status["progress"] == expected_percent
        assert status["is_finished"] is finished

    def test_returns_none_when_torrent_is_missing(
        self, torrent_service, mock_qbittorrent
    ):
        mock_qbittorrent.torrents_info.return_value = []
        assert torrent_service.get_download_status("missing") is None

    def test_returns_none_when_client_raises(
        self, torrent_service, mock_qbittorrent
    ):
        mock_qbittorrent.torrents_info.side_effect = TimeoutError("timeout")
        assert torrent_service.get_download_status("test-hash") is None


class TestTorrentServicePauseResume:

    def test_pause_sends_hash_and_returns_true(
        self, torrent_service, mock_qbittorrent
    ):
        assert torrent_service.pause_download("test-hash") is True
        mock_qbittorrent.torrents_pause.assert_called_once_with(
            torrent_hashes=["test-hash"]
        )

    def test_resume_sends_hash_and_returns_true(
        self, torrent_service, mock_qbittorrent
    ):
        assert torrent_service.resume_download("test-hash") is True
        mock_qbittorrent.torrents_resume.assert_called_once_with(
            torrent_hashes=["test-hash"]
        )

    def test_pause_returns_false_when_client_raises(
        self, torrent_service, mock_qbittorrent
    ):
        mock_qbittorrent.torrents_pause.side_effect = RuntimeError("not found")
        assert torrent_service.pause_download("missing") is False

    def test_resume_returns_false_when_client_raises(
        self, torrent_service, mock_qbittorrent
    ):
        mock_qbittorrent.torrents_resume.side_effect = RuntimeError("not found")
        assert torrent_service.resume_download("missing") is False


class TestTorrentServiceRemove:

    @pytest.mark.parametrize("delete_files", [True, False])
    def test_remove_forwards_delete_policy(
        self, torrent_service, mock_qbittorrent, delete_files
    ):
        assert torrent_service.remove_download(
            "test-hash",
            delete_files=delete_files,
        ) is True
        mock_qbittorrent.torrents_delete.assert_called_once_with(
            torrent_hashes=["test-hash"],
            delete_files=delete_files,
        )

    def test_remove_returns_false_when_client_raises(
        self, torrent_service, mock_qbittorrent
    ):
        mock_qbittorrent.torrents_delete.side_effect = RuntimeError("not found")
        assert torrent_service.remove_download("missing") is False


class TestTorrentServiceFileDetection:

    def test_selects_largest_video_file(self, torrent_service, mock_qbittorrent):
        mock_qbittorrent.torrents_info.return_value = [_torrent()]
        mock_qbittorrent.torrents_files.return_value = [
            SimpleNamespace(name="small.mp4", size=100),
            SimpleNamespace(name="feature.mkv", size=500),
            SimpleNamespace(name="feature.srt", size=5_000),
        ]
        video_file = torrent_service.get_video_file("test-hash")
        assert video_file == "/downloads/feature.mkv"
        mock_qbittorrent.torrents_files.assert_called_once_with(
            torrent_hash="test-hash"
        )

    def test_returns_none_when_no_supported_video_file(
        self, torrent_service, mock_qbittorrent
    ):
        mock_qbittorrent.torrents_info.return_value = [_torrent()]
        mock_qbittorrent.torrents_files.return_value = [
            SimpleNamespace(name="subtitles.srt", size=100),
        ]
        assert torrent_service.get_video_file("test-hash") is None

    def test_returns_none_when_torrent_is_missing(
        self, torrent_service, mock_qbittorrent
    ):
        mock_qbittorrent.torrents_info.return_value = []
        assert torrent_service.get_video_file("missing") is None
