#!/usr/bin/env pytest
"""Standalone behaviour of small wrapper commands."""

from __future__ import annotations

from pathlib import Path


def test_branch_rename_turns_words_into_a_branch_name(
    git_repo, run_script, tmp_path: Path
) -> None:
    """The first space becomes / and later spaces become -, without a helper."""
    repo = git_repo
    repo.commit_file("f.txt", "one\n", "base")

    result = run_script(
        "git-rename",
        "fix",
        "the",
        "bug",
        cwd=repo.path,
        env=repo.env,
    )

    assert result.returncode == 0, result.stderr
    assert repo.output("rev-parse", "--abbrev-ref", "HEAD") == "fix/the-bug"


def test_branch_rename_keeps_the_old_new_form(git_repo, run_script, tmp_path: Path) -> None:
    """Renaming an existing branch by name still uses git branch -M old new."""
    repo = git_repo
    repo.commit_file("f.txt", "one\n", "base")
    repo.run_git("branch", "old-name")

    result = run_script(
        "git-rename",
        "old-name",
        "new-name",
        cwd=repo.path,
        env=repo.env,
    )

    assert result.returncode == 0, result.stderr
    assert repo.output("branch", "--list", "new-name") == "new-name"
    assert repo.output("branch", "--list", "old-name") == ""


def test_rebranch_unstaged_moves_changes_to_a_new_committed_branch(
    git_repo, run_script, tmp_path: Path
) -> None:
    """Uncommitted changes move from main onto a new branch and are committed."""
    repo = git_repo
    base = repo.commit_file("f.txt", "one\n", "base")
    remote = tmp_path.parent / f"{tmp_path.name}-remote.git"
    repo.run_git("init", "--bare", "-q", "--initial-branch=main", str(remote))
    repo.run_git("remote", "add", "origin", str(remote))
    repo.run_git("push", "-q", "-u", "origin", "main")
    repo.file("f.txt").write_text("two\n")

    result = run_script(
        "git-rebranch-unstaged",
        "topic",
        cwd=repo.path,
        env=repo.env,
    )

    assert result.returncode == 0, result.stderr
    assert repo.output("rev-parse", "--abbrev-ref", "HEAD") == "topic"
    assert repo.output("rev-parse", "main") == base
    assert repo.output("show", "main:f.txt") == "one"
    assert repo.output("show", "topic:f.txt") == "two"
    assert repo.output("status", "--porcelain") == ""
    assert repo.stash_entries() == []


def test_reclone_imports_history_and_checks_it_out(git_repo, run_script, tmp_path: Path) -> None:
    """The history lands in ../newrepo without mkcd or the original worktree."""
    repo = git_repo
    repo.commit_file("f.txt", "hello\n", "base")
    work = repo.path / "work"
    work.mkdir()
    newrepo = repo.path / "newrepo"

    result = run_script(
        "git-reclone",
        cwd=work,
        env=repo.env,
    )

    assert result.returncode == 0, result.stderr
    assert (newrepo / "f.txt").read_text() == "hello\n"
    assert repo.output("-C", str(newrepo), "log", "-1", "--format=%s") == "base"
    assert repo.output("-C", str(newrepo), "rev-parse", "--abbrev-ref", "HEAD") == "main"
