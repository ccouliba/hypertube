import os
import subprocess
import sys
from pathlib import Path

import pytest


pytestmark = pytest.mark.unit


def test_dotenv_is_loaded_before_application_configuration():
    project_root = Path(__file__).resolve().parents[1]
    script = """
import os
from unittest.mock import Mock

import dotenv
dotenv.load_dotenv = lambda: os.environ.__setitem__(
    "APP_URL", "http://loaded-before-config"
)

import qbittorrentapi
client = Mock()
client.auth_log_in.return_value = True
client.app_version.return_value = "test"
qbittorrentapi.Client = Mock(return_value=client)

import app.app
assert app.app.APP_CONFIG["app"]["url"] == "http://loaded-before-config"
"""
    environment = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": str(project_root),
        "PYTHONDONTWRITEBYTECODE": "1",
        "FLASK_ENV": "testing",
        "JWT_SECRET_KEY": "test-secret-key",
        "DOWNLOAD_DIR": "/tmp/test-downloads",
    }

    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=project_root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
