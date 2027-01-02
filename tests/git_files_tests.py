#!/usr/bin/env pytest
# 0BSD (BSD Zero Clause)

"""Tests for git-files."""

from __future__ import annotations

import subprocess

from conftest import GitRepo


def run(
    git_repo: GitRepo, run_script, *args: str
) -> subprocess.CompletedProcess[str]:
    """Run git-files in *git_repo*."""
    return run_script(
        "git-files",
        *args,
        cwd=git_repo.path,
        env=git_repo.env,
    )


def test_invalid_revision_reports_git_show_failure(
    git_repo: GitRepo, run_script
) -> None:
    """An invalid single revision fails instead of producing empty output."""
    git_repo.commit_file("file.txt", "content\n", "initial")

    result = run(git_repo, run_script, "not-a-revision")

    assert result.returncode != 0
    assert result.stdout == ""
    assert "git files: git show failed:" in result.stderr
    assert "not-a-revision" in result.stderr


def test_invalid_range_reports_git_diff_failure(
    git_repo: GitRepo, run_script
) -> None:
    """An invalid revision range reports the failed diff command."""
    git_repo.commit_file("file.txt", "content\n", "initial")

    result = run(git_repo, run_script, "not-a-revision..HEAD")

    assert result.returncode != 0
    assert result.stdout == ""
    assert "git files: git diff failed:" in result.stderr
    assert "not-a-revision" in result.stderr


def test_invalid_log_range_reports_git_log_failure(
    git_repo: GitRepo, run_script
) -> None:
    """An invalid range in log mode reports the failed log command."""
    git_repo.commit_file("file.txt", "content\n", "initial")

    result = run(git_repo, run_script, "--log", "not-a-revision..HEAD")

    assert result.returncode != 0
    assert result.stdout == ""
    assert "git files: git log failed:" in result.stderr
    assert "not-a-revision" in result.stderr


def test_outside_repository_reports_git_status_failure(
    git_repo: GitRepo, run_script
) -> None:
    """Running without a repository reports the failed status command."""
    outside = git_repo.path.parent / "outside"
    outside.mkdir()

    result = run_script("git-files", cwd=outside, env=git_repo.env)

    assert result.returncode != 0
    assert result.stdout == ""
    assert "git files: git status failed:" in result.stderr
    assert "not a git repository" in result.stderr


def test_log_rejects_a_single_revision(
    git_repo: GitRepo, run_script
) -> None:
    """Log mode rejects a single revision rather than silently using show."""
    git_repo.commit_file("file.txt", "content\n", "initial")

    result = run(git_repo, run_script, "--log", "HEAD")

    assert result.returncode == 2
    assert result.stdout == ""
    assert (
        "git files: --log does not support a single revision; "
        "omit --log to show that revision\n"
    ) == result.stderr
