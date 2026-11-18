"""Тесты конфигурации запуска и исключений."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from test_selector.config import (
    DEFAULT_BETA,
    SelectionCriteria,
    load_run_config,
)
from test_selector.errors import InputDataError, RepositoryAccessError


def test_missing_base_is_input_error(project: Path) -> None:
    with pytest.raises(InputDataError) as excinfo:
        load_run_config(["--repo", str(project)])
    assert "--base" in str(excinfo.value)


def test_unknown_argument_is_input_error(project: Path) -> None:
    with pytest.raises(InputDataError):
        load_run_config(["--repo", str(project), "--base", "HEAD", "--wat"])


def test_not_a_repository_is_access_error(tmp_path: Path) -> None:
    with pytest.raises(RepositoryAccessError):
        load_run_config(["--repo", str(tmp_path), "--base", "HEAD"])


def test_missing_repo_path_is_access_error(tmp_path: Path) -> None:
    with pytest.raises(RepositoryAccessError):
        load_run_config(
            ["--repo", str(tmp_path / "nope"), "--base", "HEAD"]
        )


def test_output_outside_repo_is_input_error(project: Path) -> None:
    with pytest.raises(InputDataError):
        load_run_config(
            [
                "--repo",
                str(project),
                "--base",
                "HEAD",
                "--output",
                str(project.parent / "out.json"),
            ]
        )


def test_valid_config_defaults(project: Path) -> None:
    config = load_run_config(["--repo", str(project), "--base", "HEAD"])
    assert config.repo == project.resolve()
    assert config.base == "HEAD"
    assert config.head is None
    assert config.output_path is None
    assert config.criteria.alpha == 0.6
    assert config.criteria.beta == DEFAULT_BETA


def test_config_file_overrides_criteria(project: Path) -> None:
    path = project / "cfg.json"
    path.write_text(
        json.dumps(
            {
                "criteria": {"alpha": 0.5, "beta": 0.5},
                "excluded_dirs": ["generated"],
            }
        ),
        encoding="utf-8",
    )
    config = load_run_config(
        ["--repo", str(project), "--base", "HEAD", "--config", str(path)]
    )
    assert config.criteria.alpha == 0.5
    assert "generated" in config.excluded_dirs


def test_broken_config_file_is_input_error(project: Path) -> None:
    path = project / "cfg.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(InputDataError):
        load_run_config(
            ["--repo", str(project), "--base", "HEAD", "--config", str(path)]
        )


def test_invalid_criteria_fall_back_with_warning() -> None:
    criteria = SelectionCriteria(alpha=0.9, beta=0.9)
    fixed, warnings = criteria.validate()
    assert fixed.alpha == 0.6
    assert fixed.beta == 0.4
    assert warnings


def test_valid_criteria_passes() -> None:
    criteria = SelectionCriteria(alpha=0.5, beta=0.5)
    fixed, warnings = criteria.validate()
    assert fixed.alpha == 0.5
    assert not warnings
