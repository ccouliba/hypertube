import io
from unittest.mock import Mock

import pytest

from app.core.errors.handlers import ServiceError
from app.services.streaming import service as streaming_service


pytestmark = [pytest.mark.streaming, pytest.mark.unit]


@pytest.fixture
def downloads_root(tmp_path, monkeypatch):
    monkeypatch.setattr(streaming_service, "DOWNLOADS_ROOT", tmp_path)
    monkeypatch.setattr(streaming_service, "MIN_STREAMABLE_BYTES", 1)
    return tmp_path


class TestStreamingService:

    def test_native_file_range_returns_requested_bytes_and_headers(
        self, downloads_root
    ):
        video_path = downloads_root / "movie.mp4"
        video_path.write_bytes(b"0123456789")
        response = streaming_service.StreamingService().stream(
            str(video_path),
            "bytes=2-5",
        )
        assert response.status_code == 206
        assert response.mimetype == "video/mp4"
        assert response.headers["Content-Range"] == "bytes 2-5/10"
        assert response.headers["Content-Length"] == "4"
        assert response.headers["Accept-Ranges"] == "bytes"
        assert response.get_data() == b"2345"

    def test_native_file_without_range_returns_complete_file(self, downloads_root):
        video_path = downloads_root / "movie.webm"
        video_path.write_bytes(b"complete-video")
        response = streaming_service.StreamingService().stream(str(video_path))
        assert response.status_code == 200
        assert response.mimetype == "video/webm"
        assert response.headers["Content-Length"] == "14"
        assert response.get_data() == b"complete-video"

    def test_missing_file_raises_not_found(self, downloads_root):
        with pytest.raises(ServiceError) as error:
            streaming_service.StreamingService().stream(
                str(downloads_root / "missing.mp4")
            )
        assert error.value.status_code == 404

    def test_file_below_streaming_threshold_raises_service_unavailable(
        self, downloads_root, monkeypatch
    ):
        video_path = downloads_root / "partial.mp4"
        video_path.write_bytes(b"partial")
        monkeypatch.setattr(streaming_service, "MIN_STREAMABLE_BYTES", 100)
        with pytest.raises(ServiceError) as error:
            streaming_service.StreamingService().stream(str(video_path))
        assert error.value.status_code == 503

    def test_path_outside_downloads_root_is_rejected(self, downloads_root):
        outside_path = downloads_root.parent / "outside.mp4"
        with pytest.raises(ServiceError) as error:
            streaming_service.StreamingService().stream(str(outside_path))
        assert error.value.status_code == 500

    def test_invalid_range_raises_bad_request(self, downloads_root):
        video_path = downloads_root / "movie.mp4"
        video_path.write_bytes(b"0123456789")
        with pytest.raises(ServiceError) as error:
            streaming_service.StreamingService().stream(
                str(video_path),
                "bytes=invalid",
            )
        assert error.value.status_code == 400

    def test_non_native_file_is_remuxed_to_mp4(self, downloads_root, monkeypatch):
        video_path = downloads_root / "movie.mkv"
        video_path.write_bytes(b"mkv-data")
        process = Mock(stdout=io.BytesIO(b"remuxed-data"))
        popen = Mock(return_value=process)
        monkeypatch.setattr(streaming_service.subprocess, "Popen", popen)
        response = streaming_service.StreamingService().stream(str(video_path))
        assert response.mimetype == "video/mp4"
        assert response.get_data() == b"remuxed-data"
        command = popen.call_args.args[0]
        assert command[command.index("-c") + 1] == "copy"
        assert command[-1] == "pipe:1"
        process.kill.assert_called_once_with()
        process.wait.assert_called_once_with()
