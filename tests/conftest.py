from __future__ import annotations

from pathlib import Path
import pytest


@pytest.fixture
def tmp_workspace(tmp_path: Path) -> dict[str, Path]:
    data_dir = tmp_path / "data" / "articles"
    state_file = tmp_path / "state" / "sync_state.json"
    log_dir = tmp_path / "logs"
    data_dir.mkdir(parents=True)
    state_file.parent.mkdir(parents=True)
    log_dir.mkdir(parents=True)
    return {
        "root": tmp_path,
        "data_dir": data_dir,
        "state_file": state_file,
        "log_dir": log_dir,
    }
