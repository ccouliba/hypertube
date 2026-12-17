import importlib
from unittest.mock import Mock

import pytest
from flask import Flask, current_app

from app.core.configs import CELERY_CONFIG


pytestmark = [pytest.mark.celery, pytest.mark.unit]
celery_module = importlib.import_module("app.tasks.celery_app")


class TestCeleryFlaskContext:

    def test_flask_app_is_created_once_and_reused(
        self, app, monkeypatch
    ):
        monkeypatch.setattr(celery_module, "_flask_app", None)
        app_module = importlib.import_module("app.app")
        create_app = Mock(return_value=app)
        monkeypatch.setattr(app_module, "create_app", create_app)

        first = celery_module._get_flask_app()
        second = celery_module._get_flask_app()

        assert first is app
        assert second is app
        create_app.assert_called_once_with()

    def test_task_runs_inside_flask_app_context(self, app, monkeypatch):
        task_app = Flask("celery-context-test")
        outer_app = current_app._get_current_object()
        monkeypatch.setattr(celery_module, "_get_flask_app", lambda: task_app)

        class ContextProbeTask(celery_module.celery_app.Task):
            abstract = False

            def run(self):
                return current_app._get_current_object()

        assert ContextProbeTask()() is task_app
        assert current_app._get_current_object() is outer_app

    def test_beat_schedule_registers_video_cleanup(self):
        schedule = celery_module.celery_app.conf.beat_schedule[
            "cleanup-old-videos-daily"
        ]

        assert schedule["task"] == "tasks.cleanup_old_videos"
        assert schedule["args"] == (
            CELERY_CONFIG["maintenance"]["cleanup_days"],
        )
