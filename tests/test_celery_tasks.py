import subprocess
from unittest.mock import Mock

import pytest

from app.core.errors.handlers import APIError
from app.services.video.models import DownloadStatus
import app.tasks.downloads as download_tasks
import app.tasks.maintenance as maintenance_tasks


pytestmark = [pytest.mark.celery, pytest.mark.unit]


class TestStartTorrentDownload:

    def test_starts_torrent_and_schedules_monitor(self, monkeypatch):
        torrent = Mock()
        torrent.start_download.return_value = {"status": "started"}
        schedule_monitor = Mock()
        monkeypatch.setattr(download_tasks, "torrent_service", torrent)
        monkeypatch.setattr(
            download_tasks.monitor_torrent_status,
            "apply_async",
            schedule_monitor,
        )

        result = download_tasks.start_torrent_download.run(
            "magnet:?xt=urn:btih:hash",
            "hash",
            12,
            "movie",
        )

        assert result == {
            "status": "started",
            "torrent_url": "magnet:?xt=urn:btih:hash",
            "torrent_hash": "hash",
            "video_id": 12,
            "content_type": "movie",
            "result": {"status": "started"},
        }
        torrent.start_download.assert_called_once_with(
            "magnet:?xt=urn:btih:hash",
            "hash",
        )
        schedule_monitor.assert_called_once_with(
            args=["hash", 12, "movie"],
            countdown=download_tasks.MONITOR_INTERVAL,
        )

    def test_start_failure_requests_celery_retry(self, monkeypatch):
        torrent = Mock()
        torrent.start_download.side_effect = RuntimeError("qBittorrent unavailable")
        retry = Mock()
        monkeypatch.setattr(download_tasks, "torrent_service", torrent)
        monkeypatch.setattr(download_tasks.start_torrent_download, "retry", retry)

        result = download_tasks.start_torrent_download.run(
            "magnet:?xt=urn:btih:hash",
            "hash",
            12,
            "movie",
        )

        assert result is None
        retry.assert_called_once()
        assert retry.call_args.kwargs["exc"].args == ("qBittorrent unavailable",)


class TestMonitorTorrentStatus:

    def test_unfinished_download_updates_progress_and_schedules_next_poll(
        self, monkeypatch
    ):
        torrent = Mock()
        status = {
            "progress": 35.5,
            "state": "downloading",
            "is_finished": False,
        }
        torrent.get_download_status.return_value = status
        video_service = Mock()
        schedule_monitor = Mock()
        monkeypatch.setattr(download_tasks, "torrent_service", torrent)
        monkeypatch.setattr(
            download_tasks,
            "MovieService",
            Mock(return_value=video_service),
        )
        monkeypatch.setattr(
            download_tasks.monitor_torrent_status,
            "apply_async",
            schedule_monitor,
        )

        result = download_tasks.monitor_torrent_status.run(
            "hash",
            12,
            "movie",
            attempt=2,
        )

        assert result == status
        video_service.update_download_progress.assert_called_once_with(
            12,
            35.5,
            None,
        )
        schedule_monitor.assert_called_once_with(
            args=["hash", 12, "movie", 3],
            countdown=download_tasks.MONITOR_INTERVAL,
        )

    @pytest.mark.parametrize(
        ("state", "expected_status"),
        [
            ("error", DownloadStatus.ERROR),
            ("pausedDL", DownloadStatus.PAUSED),
        ],
    )
    def test_terminal_torrent_states_update_video_and_stop_polling(
        self, monkeypatch, state, expected_status
    ):
        torrent = Mock()
        status = {"progress": 12.0, "state": state, "is_finished": False}
        torrent.get_download_status.return_value = status
        video_service = Mock()
        schedule_monitor = Mock()
        monkeypatch.setattr(download_tasks, "torrent_service", torrent)
        monkeypatch.setattr(
            download_tasks,
            "MovieService",
            Mock(return_value=video_service),
        )
        monkeypatch.setattr(
            download_tasks.monitor_torrent_status,
            "apply_async",
            schedule_monitor,
        )

        result = download_tasks.monitor_torrent_status.run(
            "hash",
            12,
            "movie",
        )

        assert result == status
        video_service.update_download_progress.assert_called_once_with(
            12,
            12.0,
            expected_status,
        )
        schedule_monitor.assert_not_called()

    def test_finished_download_schedules_post_processing(self, monkeypatch):
        torrent = Mock()
        status = {"progress": 100.0, "state": "uploading", "is_finished": True}
        torrent.get_download_status.return_value = status
        video_service = Mock()
        process_download = Mock()
        schedule_monitor = Mock()
        monkeypatch.setattr(download_tasks, "torrent_service", torrent)
        monkeypatch.setattr(
            download_tasks,
            "MovieService",
            Mock(return_value=video_service),
        )
        monkeypatch.setattr(
            download_tasks.process_completed_download,
            "delay",
            process_download,
        )
        monkeypatch.setattr(
            download_tasks.monitor_torrent_status,
            "apply_async",
            schedule_monitor,
        )

        result = download_tasks.monitor_torrent_status.run(
            "hash",
            12,
            "movie",
        )

        assert result == status
        video_service.update_download_progress.assert_called_once_with(
            12,
            100.0,
            None,
        )
        process_download.assert_called_once_with("hash", 12, "movie")
        schedule_monitor.assert_not_called()

    def test_stale_video_stops_monitoring(self, monkeypatch):
        torrent = Mock()
        status = {"progress": 35.5, "state": "downloading", "is_finished": False}
        torrent.get_download_status.return_value = status
        video_service = Mock()
        video_service.update_download_progress.side_effect = APIError(404)
        schedule_monitor = Mock()
        monkeypatch.setattr(download_tasks, "torrent_service", torrent)
        monkeypatch.setattr(
            download_tasks,
            "MovieService",
            Mock(return_value=video_service),
        )
        monkeypatch.setattr(
            download_tasks.monitor_torrent_status,
            "apply_async",
            schedule_monitor,
        )

        result = download_tasks.monitor_torrent_status.run(
            "hash",
            12,
            "movie",
        )

        assert result == status
        schedule_monitor.assert_not_called()

    def test_monitor_timeout_marks_video_as_error(self, monkeypatch):
        torrent = Mock()
        torrent.get_download_status.return_value = None
        video_service = Mock()
        schedule_monitor = Mock()
        monkeypatch.setattr(download_tasks, "torrent_service", torrent)
        monkeypatch.setattr(download_tasks, "MONITOR_MAX_ATTEMPTS", 1)
        monkeypatch.setattr(
            download_tasks,
            "MovieService",
            Mock(return_value=video_service),
        )
        monkeypatch.setattr(
            download_tasks.monitor_torrent_status,
            "apply_async",
            schedule_monitor,
        )

        result = download_tasks.monitor_torrent_status.run(
            "hash",
            12,
            "movie",
            attempt=0,
        )

        assert result is None
        video_service.update_download_progress.assert_called_once_with(
            12,
            0.0,
            DownloadStatus.ERROR,
        )
        schedule_monitor.assert_not_called()


class TestProcessCompletedDownload:

    def test_missing_video_file_stops_post_processing(self, monkeypatch):
        torrent = Mock()
        torrent.get_video_file.return_value = None
        convert = Mock()
        monkeypatch.setattr(download_tasks, "torrent_service", torrent)
        monkeypatch.setattr(download_tasks.convert_video, "delay", convert)

        result = download_tasks.process_completed_download.run(
            "hash",
            12,
            "movie",
        )

        assert result == {"status": "no_video_found", "torrent_hash": "hash"}
        convert.assert_not_called()

    def test_native_video_is_completed_without_conversion(self, monkeypatch):
        torrent = Mock()
        torrent.get_video_file.return_value = "/downloads/movie.mp4"
        video_service = Mock()
        convert = Mock()
        monkeypatch.setattr(download_tasks, "torrent_service", torrent)
        monkeypatch.setattr(
            download_tasks,
            "MovieService",
            Mock(return_value=video_service),
        )
        monkeypatch.setattr(download_tasks.convert_video, "delay", convert)

        result = download_tasks.process_completed_download.run(
            "hash",
            12,
            "movie",
        )

        assert result == {
            "status": "processed",
            "video_id": 12,
            "video_file": "/downloads/movie.mp4",
            "torrent_hash": "hash",
        }
        video_service.complete_download.assert_called_once_with(
            12,
            "/downloads/movie.mp4",
        )
        convert.assert_not_called()

    def test_non_native_video_schedules_conversion(self, monkeypatch):
        torrent = Mock()
        torrent.get_video_file.return_value = "/downloads/movie.mkv"
        video_service = Mock()
        convert = Mock()
        monkeypatch.setattr(download_tasks, "torrent_service", torrent)
        monkeypatch.setattr(
            download_tasks,
            "MovieService",
            Mock(return_value=video_service),
        )
        monkeypatch.setattr(download_tasks.convert_video, "delay", convert)

        result = download_tasks.process_completed_download.run(
            "hash",
            12,
            "movie",
        )

        assert result["status"] == "processed"
        video_service.complete_download.assert_called_once_with(
            12,
            "/downloads/movie.mkv",
        )
        convert.assert_called_once_with(
            12,
            "movie",
            "/downloads/movie.mkv",
        )


class TestConvertVideo:

    def test_mp4_input_is_skipped(self, tmp_path, monkeypatch):
        input_path = tmp_path / "movie.mp4"
        input_path.write_bytes(b"mp4-data")
        run = Mock()
        monkeypatch.setattr(download_tasks.subprocess, "run", run)

        result = download_tasks.convert_video.run(
            12,
            "movie",
            str(input_path),
        )

        assert result == {"status": "skipped", "file": str(input_path)}
        run.assert_not_called()
        assert input_path.exists()

    def test_successful_remux_updates_path_and_removes_source(
        self, tmp_path, monkeypatch
    ):
        input_path = tmp_path / "movie.mkv"
        input_path.write_bytes(b"mkv-data")
        run = Mock(return_value=subprocess.CompletedProcess([], 0, stderr=b""))
        video_service = Mock()
        monkeypatch.setattr(download_tasks.subprocess, "run", run)
        monkeypatch.setattr(
            download_tasks,
            "MovieService",
            Mock(return_value=video_service),
        )

        result = download_tasks.convert_video.run(
            12,
            "movie",
            str(input_path),
        )

        output_path = str(tmp_path / "movie.mp4")
        assert result == {"status": "converted", "output": output_path}
        run.assert_called_once()
        video_service.update.assert_called_once_with(12, {"file_path": output_path})
        assert not input_path.exists()

    def test_failed_remux_returns_ffmpeg_error(self, tmp_path, monkeypatch):
        input_path = tmp_path / "movie.mkv"
        input_path.write_bytes(b"mkv-data")
        monkeypatch.setattr(
            download_tasks.subprocess,
            "run",
            Mock(
                return_value=subprocess.CompletedProcess(
                    [], 1, stderr=b"unsupported codec"
                )
            ),
        )
        video_service = Mock()
        monkeypatch.setattr(
            download_tasks,
            "MovieService",
            Mock(return_value=video_service),
        )

        result = download_tasks.convert_video.run(
            12,
            "movie",
            str(input_path),
        )

        assert result == {"status": "error", "error": "unsupported codec"}
        video_service.update.assert_not_called()
        assert input_path.exists()


class TestMaintenanceTask:

    def test_cleanup_delegates_retention_to_service(self, monkeypatch):
        service = Mock()
        service.cleanup_old_videos.return_value = {
            "movies_deleted": 2,
            "tvshows_deleted": 1,
        }
        monkeypatch.setattr(
            maintenance_tasks,
            "MaintenanceService",
            Mock(return_value=service),
        )

        result = maintenance_tasks.cleanup_old_videos.run(days=45)

        assert result == {"movies_deleted": 2, "tvshows_deleted": 1}
        service.cleanup_old_videos.assert_called_once_with(45)
