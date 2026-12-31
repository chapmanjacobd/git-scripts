#!/usr/bin/env pytest
# 0BSD (BSD Zero Clause)

"""Tests for git-file-history."""

from __future__ import annotations

import subprocess

from conftest import GitRepo


def run(
    git_repo: GitRepo, run_script, *args: str
) -> subprocess.CompletedProcess[str]:
    """Run git-file-history in *git_repo*."""
    return run_script(
        "git-file-history",
        *args,
        cwd=git_repo.path,
        env=git_repo.env,
    )


def test_help_is_available_with_short_and_long_options(git_repo: GitRepo, run_script) -> None:
    """Both help options print usage without invoking Git."""
    for option in ("-h", "--help"):
        result = run(git_repo, run_script, option)

        assert result.returncode == 0
        assert result.stderr == ""
        assert result.stdout.startswith("usage: git file-history [--] <path>\n")
        assert "exactly one path" in result.stdout


def test_no_path_prints_usage_error(git_repo: GitRepo, run_script) -> None:
    """A path is required."""
    result = run(git_repo, run_script)

    assert result.returncode == 2
    assert result.stdout == ""
    assert "git file-history: a path is required\n" in result.stderr
    assert "usage: git file-history [--] <path>\n" in result.stderr


def test_one_path_preserves_git_log_output_and_status(
    git_repo: GitRepo, run_script
) -> None:
    """A single path delegates unchanged to git log --follow."""
    git_repo.commit_file("old.txt", "one\n", "add old path")
    git_repo.run_git("mv", "old.txt", "new.txt")
    git_repo.run_git("commit", "-m", "rename path")
    git_repo.commit_file("new.txt", "two\n", "update new path")

    result = run(git_repo, run_script, "new.txt")
    expected = git_repo.run_git("log", "--follow", "-p", "--", "new.txt")

    assert result.returncode == expected.returncode
    assert result.stdout == expected.stdout
    assert result.stderr == expected.stderr


def test_multiple_paths_are_rejected_after_separator(
    git_repo: GitRepo, run_script
) -> None:
    """Multiple paths are rejected because --follow cannot combine them."""
    result = run(git_repo, run_script, "--", "one.txt", "two.txt")

    assert result.returncode == 2
    assert result.stdout == ""
    assert (
        "git file-history: multiple paths are not supported; "
        "git log --follow requires exactly one pathspec\n"
    ) in result.stderr
    assert "usage: git file-history [--] <path>\n" in result.stderr


def test_path_starting_with_dash_is_safe_after_separator(
    git_repo: GitRepo, run_script
) -> None:
    """The separator allows a path beginning with a dash."""
    git_repo.commit_file("-strange.txt", "content\n", "add dash path")

    result = run(git_repo, run_script, "--", "-strange.txt")
    expected = git_repo.run_git("log", "--follow", "-p", "--", "-strange.txt")

    assert result.returncode == expected.returncode
    assert result.stdout == expected.stdout
    assert result.stderr == expected.stderr
