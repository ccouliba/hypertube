from unittest.mock import Mock

import pytest

import app.services.maintenance.service as maintenance_module
from app.services.maintenance.service import MaintenanceService


pytestmark = [pytest.mark.maintenance, pytest.mark.unit]


class TestMaintenanceService:

    def test_cleanup_passes_retention_and_aggregates_deleted_counts(
        self, monkeypatch
    ):
        movie_dao = Mock()
        movie_dao.cleanup_old_videos.return_value = 3
        tvshow_dao = Mock()
        tvshow_dao.cleanup_old_videos.return_value = 2
        monkeypatch.setattr(
            maintenance_module,
            "MovieDAO",
            Mock(return_value=movie_dao),
        )
        monkeypatch.setattr(
            maintenance_module,
            "TVShowDAO",
            Mock(return_value=tvshow_dao),
        )

        result = MaintenanceService().cleanup_old_videos(days=45)

        assert result == {
            "movies_deleted": 3,
            "tvshows_deleted": 2,
            "total_deleted": 5,
            "days": 45,
        }
        movie_dao.cleanup_old_videos.assert_called_once_with(45)
        tvshow_dao.cleanup_old_videos.assert_called_once_with(45)

    def test_cleanup_returns_zero_counts_when_nothing_is_expired(
        self, monkeypatch
    ):
        movie_dao = Mock()
        movie_dao.cleanup_old_videos.return_value = 0
        tvshow_dao = Mock()
        tvshow_dao.cleanup_old_videos.return_value = 0
        monkeypatch.setattr(
            maintenance_module,
            "MovieDAO",
            Mock(return_value=movie_dao),
        )
        monkeypatch.setattr(
            maintenance_module,
            "TVShowDAO",
            Mock(return_value=tvshow_dao),
        )

        result = MaintenanceService().cleanup_old_videos(days=30)

        assert result == {
            "movies_deleted": 0,
            "tvshows_deleted": 0,
            "total_deleted": 0,
            "days": 30,
        }

    def test_cleanup_propagates_dao_errors(self, monkeypatch):
        movie_dao = Mock()
        movie_dao.cleanup_old_videos.return_value = 1
        tvshow_dao = Mock()
        tvshow_dao.cleanup_old_videos.side_effect = RuntimeError(
            "database unavailable"
        )
        monkeypatch.setattr(
            maintenance_module,
            "MovieDAO",
            Mock(return_value=movie_dao),
        )
        monkeypatch.setattr(
            maintenance_module,
            "TVShowDAO",
            Mock(return_value=tvshow_dao),
        )

        with pytest.raises(RuntimeError, match="database unavailable"):
            MaintenanceService().cleanup_old_videos(days=30)

        movie_dao.cleanup_old_videos.assert_called_once_with(30)
        tvshow_dao.cleanup_old_videos.assert_called_once_with(30)
