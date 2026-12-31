#!/usr/bin/env pytest
"""Coverage for flags folded into existing commands."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from conftest import GitRepo

ROOT = Path(__file__).resolve().parent.parent


def run(repo: GitRepo, script: str, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    """Run a repository script in *repo*."""
    command = [str(ROOT / script), *args]
    if script == "git-divergent":
        command = [sys.executable, str(ROOT / script), *args]
    return subprocess.run(
        command,
        cwd=repo.path,
        env=env if env is not None else repo.env,
        text=True,
        capture_output=True,
        check=False,
    )


def test_tags_delete_removes_local_and_remote_tag(git_repo: GitRepo, tmp_path: Path) -> None:
    """git tags --delete removes the tag locally and on origin."""
    remote = tmp_path / "remote.git"
    git_repo.run_git("init", "-q", "--bare", str(remote))
    git_repo.commit_file("a.txt", "a\n", "base")
    git_repo.run_git("remote", "add", "origin", str(remote))
    git_repo.run_git("tag", "v1")
    git_repo.run_git("push", "-q", "origin", "v1")

    result = run(git_repo, "git-tags", "--delete", "v1")

    assert result.returncode == 0, result.stderr
    assert git_repo.output("tag", "--list") == ""
    assert subprocess.run(
        ["git", "-C", str(remote), "tag", "--list"],
        capture_output=True, text=True, check=True,
    ).stdout.strip() == ""


def test_conflicts_keep_local_resets_and_restores_deleted(git_repo: GitRepo) -> None:
    """git conflicts --keep-local restores a tracked file deleted in the worktree."""
    git_repo.commit_file("a.txt", "a\n", "base")
    git_repo.file("a.txt").unlink()

    result = run(git_repo, "git-conflicts", "--keep-local")

    assert result.returncode == 0, result.stderr
    assert git_repo.file("a.txt").read_text() == "a\n"


def test_amend_reset_author_rewrites_author(git_repo: GitRepo) -> None:
    """git amend --reset-author resets the selected commit's identity."""
    git_repo.commit_file("a.txt", "a\n", "base")
    git_repo.file("b.txt").write_text("b\n")
    git_repo.run_git("add", "b.txt")
    subprocess.run(
        [
            "git", "commit", "-m", "other",
            "--author", "Other <other@example.com>",
        ],
        cwd=git_repo.path, env=git_repo.env, check=True, capture_output=True, text=True,
    )
    env = git_repo.env
    env["GIT_SEQUENCE_EDITOR"] = "true"
    env["GIT_EDITOR"] = "true"

    result = run(git_repo, "git-amend", "--reset-author", "HEAD~1", env=env)

    assert result.returncode == 0, result.stderr
    assert git_repo.output("show", "-s", "--format=%an", "HEAD") == "Test User"


def test_diff_filter_added_and_deleted(git_repo: GitRepo) -> None:
    """git diff-filter selects added or deleted diff lines."""
    git_repo.commit_file("a.txt", "one\ntwo\n", "base")
    git_repo.file("a.txt").write_text("one\nTHREE\n")
    git_repo.file("b.txt").write_text("new\n")
    git_repo.run_git("add", "b.txt")

    added = run(git_repo, "git-diff-filter", "--added")
    deleted = run(git_repo, "git-diff-filter", "--deleted")

    assert added.returncode == 0, added.stderr
    assert "THREE" in added.stdout
    assert "two" not in added.stdout.splitlines()[0]
    assert deleted.returncode == 0, deleted.stderr
    assert "two" in deleted.stdout
    assert "THREE" not in deleted.stdout


def test_diff_branch_flags(git_repo: GitRepo, tmp_path: Path) -> None:
    """git diff-branch supports changed-files and all-remote-branch views."""
    git_repo.commit_file("a.txt", "a\n", "base")
    remote = tmp_path / "remote.git"
    git_repo.run_git("init", "-q", "--bare", str(remote))
    git_repo.run_git("remote", "add", "origin", str(remote))
    git_repo.run_git("checkout", "-q", "-b", "feature")
    git_repo.commit_file("b.txt", "b\n", "feature")
    git_repo.run_git("push", "-q", "origin", "main", "feature")

    files = run(git_repo, "git-diff-branch", "main", "--name-status")
    all_branches = run(git_repo, "git-diff-branch", "--all")

    assert files.returncode == 0, files.stderr
    assert "b.txt" in files.stdout
    assert all_branches.returncode == 0, all_branches.stderr
    assert "origin/feature" in all_branches.stdout


def test_ls_flags_and_files_xy(git_repo: GitRepo) -> None:
    """git ls gains ignored/status filters and git files gains --xy."""
    git_repo.commit_file("a.txt", "a\n", "base")
    git_repo.file(".gitignore").write_text("ignored.txt\n")
    git_repo.file("ignored.txt").write_text("x\n")
    git_repo.file("a.txt").write_text("staged\n")
    git_repo.run_git("add", "a.txt")
    git_repo.file("a.txt").write_text("unstaged\n")

    ignored = run(git_repo, "git-ls", "--ignored")
    status = run(git_repo, "git-ls", "--status", "H")
    xy = run(git_repo, "git-files", "--xy=MM")

    assert ignored.returncode == 0, ignored.stderr
    assert ignored.stdout.strip() == "ignored.txt"
    assert status.returncode == 0, status.stderr
    assert status.stdout.strip() == "a.txt"
    assert xy.returncode == 0, xy.stderr
    assert xy.stdout.strip() == "a.txt"


def test_wt_create_and_clean(git_repo: GitRepo) -> None:
    """git wt creates a linked worktree and clean removes it."""
    git_repo.commit_file("a.txt", "a\n", "base")

    created = run(git_repo, "git-wt", "create", "feature", "demo")

    assert created.returncode == 0, created.stderr
    target = Path(created.stdout.strip())
    assert target.exists()
    assert target.name == "demo"
    assert target.parent.name == "feature"

    cleaned = run(git_repo, "git-wt", "clean")

    assert cleaned.returncode == 0, cleaned.stderr
    assert not target.exists()
    assert cleaned.stdout.strip() == str(git_repo.path)


def test_undelete_pick(git_repo: GitRepo, tmp_path: Path) -> None:
    """git undelete --pick restores the file selected with fzf."""
    git_repo.commit_file("gone.txt", "data\n", "base")
    git_repo.run_git("rm", "-q", "gone.txt")
    git_repo.run_git("commit", "-qm", "delete")
    bindir = tmp_path / "bin"
    bindir.mkdir()
    fzf = bindir / "fzf"
    fzf.write_text("#!/bin/sh\ncat\n")
    fzf.chmod(0o755)
    env = git_repo.env
    env["PATH"] = f"{bindir}{os.pathsep}{env['PATH']}"

    result = run(git_repo, "git-undelete", "--pick", env=env)

    assert result.returncode == 0, result.stderr
    assert git_repo.file("gone.txt").read_text() == "data\n"


def test_check_prs_help_uses_new_name(git_repo: GitRepo) -> None:
    """The renamed PR checker exposes git check-prs in its usage."""
    result = run(git_repo, "git-check-prs", "--help")

    assert result.returncode == 0
    assert "git check-prs" in result.stdout
