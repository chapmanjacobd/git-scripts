#!/usr/bin/env pytest

"""Tests for git-create-empty."""

from __future__ import annotations

from pathlib import Path

import pytest


def test_creates_unborn_branch_and_preserves_untracked_files(
    git_repo, run_script
) -> None:
    """Tracked files are removed while untracked files remain."""
    git_repo.commit_file("tracked.txt", "tracked\n", "base")
    git_repo.commit_file(".gitignore", "ignored.txt\n", "ignore")
    git_repo.file("untracked.txt").write_text("untracked\n")
    git_repo.file("ignored.txt").write_text("ignored\n")
    base = git_repo.rev_parse()

    result = run_script(
        "git-create-empty", "empty", cwd=git_repo.path, env=git_repo.env
    )

    assert result.returncode == 0, result.stderr
    assert git_repo.output("symbolic-ref", "HEAD") == "refs/heads/empty"
    assert (
        git_repo.run_git("rev-parse", "--verify", "empty", check=False).returncode != 0
    )
    assert git_repo.output("ls-files") == ""
    assert not git_repo.file("tracked.txt").exists()
    assert not git_repo.file(".gitignore").exists()
    assert git_repo.file("untracked.txt").read_text() == "untracked\n"
    assert git_repo.file("ignored.txt").read_text() == "ignored\n"
    assert git_repo.rev_parse("main") == base


@pytest.mark.parametrize("dirt", ["modified", "staged"])
def test_refuses_dirty_worktree_without_force(git_repo, run_script, dirt: str) -> None:
    """Tracked and staged changes are still refused without --force."""
    git_repo.commit_file("tracked.txt", "base\n", "base")
    git_repo.file("tracked.txt").write_text("changed\n")
    if dirt == "staged":
        git_repo.run_git("add", "tracked.txt")
    head = git_repo.output("symbolic-ref", "HEAD")

    result = run_script(
        "git-create-empty", "empty", cwd=git_repo.path, env=git_repo.env
    )

    assert result.returncode == 1
    assert "working tree has tracked or staged changes" in result.stderr
    assert git_repo.output("symbolic-ref", "HEAD") == head
    assert git_repo.file("tracked.txt").exists()


@pytest.mark.parametrize("dirt", ["modified", "untracked", "ignored"])
def test_force_discards_dirty_worktree(git_repo, run_script, dirt: str) -> None:
    """--force discards all files and still creates the empty branch."""
    git_repo.commit_file(".gitignore", "ignored.txt\n", "ignore")
    git_repo.commit_file("tracked.txt", "base\n", "base")
    if dirt == "modified":
        git_repo.file("tracked.txt").write_text("changed\n")
    elif dirt == "untracked":
        git_repo.file("untracked.txt").write_text("new\n")
    else:
        git_repo.file("ignored.txt").write_text("ignored\n")

    result = run_script(
        "git-create-empty", "--force", "empty", cwd=git_repo.path, env=git_repo.env
    )

    assert result.returncode == 0, result.stderr
    assert git_repo.output("symbolic-ref", "HEAD") == "refs/heads/empty"
    assert sorted(path.name for path in git_repo.path.iterdir()) == [".git"]


def test_rejects_existing_branch(git_repo, run_script) -> None:
    """An existing branch name would inherit old history, so it is rejected."""
    git_repo.commit_file("tracked.txt", "base\n", "base")
    git_repo.run_git("branch", "existing")

    result = run_script(
        "git-create-empty", "existing", cwd=git_repo.path, env=git_repo.env
    )

    assert result.returncode == 1
    assert "branch already exists" in result.stderr
    assert git_repo.output("symbolic-ref", "HEAD") == "refs/heads/main"
    assert git_repo.file("tracked.txt").exists()


def test_rejects_invalid_branch_name(git_repo, run_script) -> None:
    """Invalid ref names fail before any worktree mutation."""
    git_repo.commit_file("tracked.txt", "base\n", "base")

    result = run_script(
        "git-create-empty", "bad..name", cwd=git_repo.path, env=git_repo.env
    )

    assert result.returncode == 1
    assert "invalid branch name" in result.stderr
    assert git_repo.output("symbolic-ref", "HEAD") == "refs/heads/main"
    assert git_repo.file("tracked.txt").exists()


@pytest.mark.parametrize("args", [(), ("one", "two")])
def test_requires_exactly_one_branch_argument(git_repo, run_script, args) -> None:
    """Usage errors exit with status 2."""
    result = run_script("git-create-empty", *args, cwd=git_repo.path, env=git_repo.env)

    assert result.returncode == 2
    assert "usage:" in result.stderr


def test_works_inside_linked_worktree(git_repo, run_script, tmp_path: Path) -> None:
    """The index path is resolved via git so linked worktrees work."""
    base = git_repo.commit_file("tracked.txt", "base\n", "base")
    worktree = tmp_path / "wt"
    git_repo.run_git("worktree", "add", "-q", "-b", "linked", str(worktree))
    (worktree / "extra.txt").write_text("extra\n")

    result = run_script(
        "git-create-empty", "--force", "empty", cwd=worktree, env=git_repo.env
    )

    assert result.returncode == 0, result.stderr
    assert (
        git_repo.output("-C", str(worktree), "symbolic-ref", "HEAD")
        == "refs/heads/empty"
    )
    assert sorted(path.name for path in worktree.iterdir()) == [".git"]
    assert git_repo.rev_parse("main") == base
    assert git_repo.file("tracked.txt").read_text() == "base\n"
