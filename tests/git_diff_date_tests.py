# 0BSD (BSD Zero Clause)

"""Tests for git-diff-date."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest


def test_empty_date_is_rejected(load_script, capfd: pytest.CaptureFixture[str]) -> None:
    """An empty date is a usage error rather than an unbounded query."""
    diff_date = load_script("git-diff-date")

    assert diff_date.main([]) == 2

    captured = capfd.readouterr()
    assert "date is required" in captured.err


def test_date_arguments_with_spaces_are_preserved(
    load_script, git_repo, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    """Separate date arguments are joined into one date for Git."""
    diff_date = load_script("git-diff-date")
    monkeypatch.setattr(diff_date.shutil, "which", lambda _: None)
    git_repo.commit_file("file.txt", "base\n", "base")
    git_repo.file("file.txt").write_text("working\n")

    result = diff_date.main(["2023-11-14", "00:00:00"])

    assert result == 0
    captured = capfd.readouterr()
    assert "base" in captured.out
    assert "-base" in captured.out
    assert "+working" in captured.out


def test_log_failure_is_reported(
    load_script, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    """A failed log process stops before the later revision lookup."""
    diff_date = load_script("git-diff-date")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(diff_date.shutil, "which", lambda _: None)

    result = diff_date.main(["2000-01-01"])

    assert result == 128
    assert "git log failed" in capfd.readouterr().err


def test_pager_failure_is_reported(
    load_script, git_repo, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    """A pager that exits unsuccessfully is not treated as a successful log."""
    diff_date = load_script("git-diff-date")
    false = shutil.which("false")
    assert false is not None
    monkeypatch.setattr(diff_date.shutil, "which", lambda _: false)
    git_repo.commit_file("file.txt", "base\n", "base")

    result = diff_date.main(["2000-01-01"])

    assert result == 1
    assert "pager failed" in capfd.readouterr().err


def test_diff_failure_is_reported(
    load_script, git_repo, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    """A failed diff is returned instead of being silently ignored."""
    diff_date = load_script("git-diff-date")
    false = shutil.which("false")
    assert false is not None
    monkeypatch.setattr(diff_date.shutil, "which", lambda _: None)
    monkeypatch.setenv("GIT_EXTERNAL_DIFF", false)
    git_repo.commit_file("file.txt", "base\n", "base")
    git_repo.file("file.txt").write_text("working\n")

    result = diff_date.main(["2023-11-15", "00:00:00"])

    assert result == 128
    assert "git diff failed" in capfd.readouterr().err
