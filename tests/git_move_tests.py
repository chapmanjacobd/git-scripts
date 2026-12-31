#!/usr/bin/env pytest

"""Tests for git-move."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from conftest import GitRepo


def make_repo(path: Path, env: dict[str, str]) -> GitRepo:
    """Create a deterministic repository in *path*."""
    path.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(path)], env=env, check=True)
    repo = GitRepo(path)
    repo.run_git("config", "user.name", "Test User")
    repo.run_git("config", "user.email", "test@example.com")
    repo.run_git("config", "commit.gpgsign", "false")
    repo.run_git("config", "tag.gpgsign", "false")
    return repo


def test_moves_head_to_unchecked_out_branch(git_repo, run_script) -> None:
    """A commit moves to another local branch and the source branch resets."""
    repo = git_repo
    base = repo.commit_file("base.txt", "base\n", "base")
    repo.run_git("branch", "other")
    tip = repo.commit_file("tip.txt", "tip\n", "tip")

    result = run_script("git-move", "other", cwd=repo.path, env=repo.env)

    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("Move 1 commit(s) from main to other")
    assert repo.rev_parse("main") == base
    assert repo.output("show", "other:tip.txt") == "tip"
    assert repo.output("log", "-1", "--format=%s", "other") == "tip"
    assert repo.output("log", "-1", "--format=%s", "main") == "base"
    assert not repo.file("tip.txt").exists()
    assert repo.output("worktree", "list", "--porcelain").count("worktree ") == 1
    assert tip != base
    assert "Moved 1 commit(s) from main to other." in result.stdout
    assert repo.output("status", "--short") == ""


def test_moves_multiple_commits_to_linked_worktree(git_repo, run_script) -> None:
    """The last N commits move onto the branch checked out in a worktree."""
    repo = git_repo
    base = repo.commit_file("base.txt", "base\n", "base")
    worktree = repo.path.parent / "feature-worktree"
    repo.run_git("worktree", "add", "-q", "-b", "feature", str(worktree), "main")
    repo.commit_file("one.txt", "one\n", "one")
    repo.commit_file("two.txt", "two\n", "two")

    result = run_script(
        "git-move", "-n", "2", str(worktree), cwd=repo.path, env=repo.env
    )

    assert result.returncode == 0, result.stderr
    assert repo.rev_parse("main") == base
    assert (worktree / "one.txt").read_text() == "one\n"
    assert (worktree / "two.txt").read_text() == "two\n"
    assert repo.output("log", "--reverse", "--format=%s", f"{base}..feature").splitlines() == [
        "one",
        "two",
    ]
    assert not repo.file("one.txt").exists()
    assert not repo.file("two.txt").exists()
    assert "Moved 2 commit(s) from main to feature." in result.stdout
    assert repo.output("status", "--short") == ""
    flow = subprocess.run(
        ["git", "-C", str(worktree), "status", "--short"],
        text=True,
        capture_output=True,
        check=True,
    )
    assert flow.stdout == ""


def test_moves_range_to_different_repository(git_repo, run_script, tmp_path: Path) -> None:
    """A range is cherry-picked into another repository at its checked-out branch."""
    repo = git_repo
    base = repo.commit_file("base.txt", "base\n", "base")
    first = repo.commit_file("first.txt", "first\n", "first")
    second = repo.commit_file("second.txt", "second\n", "second")
    other = make_repo(tmp_path / "other-repo", repo.env)
    other.commit_file("other-base.txt", "other\n", "other base")

    result = run_script(
        "git-move",
        f"{base}..{second}",
        str(other.path),
        cwd=repo.path,
        env=repo.env,
    )

    assert result.returncode == 0, result.stderr
    assert repo.rev_parse("main") == base
    assert not repo.file("first.txt").exists()
    assert not repo.file("second.txt").exists()
    assert other.file("first.txt").read_text() == "first\n"
    assert other.file("second.txt").read_text() == "second\n"
    assert other.output(
        "log", "--reverse", "--format=%s", "HEAD~2..HEAD"
    ).splitlines() == ["first", "second"]
    assert other.output("log", "-2", "--format=%an") == "Test User\nTest User"
    assert first != second
    assert "Moved 2 commit(s) from main to main." in result.stdout


def test_moves_to_named_branch_in_other_repository(
    git_repo, run_script, tmp_path: Path
) -> None:
    """path:branch targets a branch that is not checked out in that repository."""
    repo = git_repo
    base = repo.commit_file("base.txt", "base\n", "base")
    repo.commit_file("tip.txt", "tip\n", "tip")
    other = make_repo(tmp_path / "other-repo", repo.env)
    other_base = other.commit_file("other-base.txt", "other\n", "other base")
    other.run_git("branch", "release")
    other_head = other.rev_parse("main")

    result = run_script(
        "git-move", "HEAD", f"{other.path}:release", cwd=repo.path, env=repo.env
    )

    assert result.returncode == 0, result.stderr
    assert repo.rev_parse("main") == base
    assert not repo.file("tip.txt").exists()
    assert other.rev_parse("main") == other_head
    assert other.output("log", "--format=%s", f"{other_base}..release") == "tip"
    assert other.output("show", "release:tip.txt") == "tip"
    assert other.output("worktree", "list", "--porcelain").count("worktree ") == 1


def test_copies_with_no_reset(git_repo, run_script) -> None:
    """--no-reset leaves the source branch and working tree untouched."""
    repo = git_repo
    repo.commit_file("base.txt", "base\n", "base")
    repo.run_git("branch", "other")
    tip = repo.commit_file("tip.txt", "tip\n", "tip")

    result = run_script(
        "git-move", "--no-reset", "other", cwd=repo.path, env=repo.env
    )

    assert result.returncode == 0, result.stderr
    assert repo.rev_parse("main") == tip
    assert repo.file("tip.txt").read_text() == "tip\n"
    assert repo.output("show", "other:tip.txt") == "tip"
    assert "Copied 1 commit(s) from main to other." in result.stdout


def test_dry_run_prints_plan_and_changes_nothing(git_repo, run_script) -> None:
    """--dry-run reports the source reset and destination without mutation."""
    repo = git_repo
    base = repo.commit_file("base.txt", "base\n", "base")
    repo.run_git("branch", "other")
    tip = repo.commit_file("tip.txt", "tip\n", "tip")

    result = run_script(
        "git-move", "--dry-run", "other", cwd=repo.path, env=repo.env
    )

    assert result.returncode == 0, result.stderr
    assert repo.rev_parse("main") == tip
    assert repo.rev_parse("other") == base
    assert repo.file("tip.txt").read_text() == "tip\n"
    assert "Dry run: no changes made." in result.stdout
    assert f"Reset main to {base[:7]}." in result.stdout


def test_refuses_dirty_source(git_repo, run_script) -> None:
    """Tracked source changes prevent moving the commit."""
    repo = git_repo
    repo.commit_file("base.txt", "base\n", "base")
    repo.run_git("branch", "other")
    tip = repo.commit_file("tip.txt", "tip\n", "tip")
    repo.file("base.txt").write_text("dirty\n")

    result = run_script("git-move", "other", cwd=repo.path, env=repo.env)

    assert result.returncode == 1
    assert "source worktree has changes" in result.stderr
    assert repo.rev_parse("main") == tip
    assert repo.rev_parse("other") == repo.rev_parse("main^")


def test_refuses_dirty_destination_worktree(git_repo, run_script) -> None:
    """Tracked changes in the destination worktree prevent moving the commit."""
    repo = git_repo
    repo.commit_file("base.txt", "base\n", "base")
    worktree = repo.path.parent / "dirty-worktree"
    repo.run_git("worktree", "add", "-q", "-b", "feature", str(worktree), "main")
    (worktree / "base.txt").write_text("dirty\n")
    tip = repo.commit_file("tip.txt", "tip\n", "tip")

    result = run_script(
        "git-move", str(worktree), cwd=repo.path, env=repo.env
    )

    assert result.returncode == 1
    assert "destination worktree has changes" in result.stderr
    assert repo.rev_parse("main") == tip
    assert repo.run_git("rev-parse", "--verify", "feature", check=False).returncode == 0


def test_refuses_same_branch_and_missing_branch(git_repo, run_script) -> None:
    """The source branch and nonexistent branches cannot be destinations."""
    repo = git_repo
    repo.commit_file("base.txt", "base\n", "base")
    tip = repo.commit_file("tip.txt", "tip\n", "tip")

    same = run_script("git-move", "main", cwd=repo.path, env=repo.env)
    missing = run_script("git-move", "missing", cwd=repo.path, env=repo.env)

    assert same.returncode == 1
    assert "same branch" in same.stderr
    assert missing.returncode == 1
    assert "does not exist: missing" in missing.stderr
    assert repo.rev_parse("main") == tip


def test_refuses_merge_commit(git_repo, run_script) -> None:
    """A merge commit cannot be moved as a single linear commit."""
    repo = git_repo
    repo.commit_file("base.txt", "base\n", "base")
    repo.run_git("checkout", "-q", "-b", "side")
    repo.commit_file("side.txt", "side\n", "side")
    repo.run_git("checkout", "-q", "main")
    repo.commit_file("main.txt", "main\n", "main")
    repo.run_git("merge", "--no-ff", "-m", "merge side", "side")
    repo.run_git("branch", "other")
    tip = repo.rev_parse()

    result = run_script("git-move", "other", cwd=repo.path, env=repo.env)

    assert result.returncode == 1
    assert "merge commit cannot be moved" in result.stderr
    assert repo.rev_parse("main") == tip


def test_conflict_leaves_source_untouched_and_cherry_pick_in_progress(
    git_repo, run_script
) -> None:
    """A conflicting cherry-pick stops in the destination worktree."""
    repo = git_repo
    repo.commit_file("f.txt", "base\n", "base")
    worktree = repo.path.parent / "conflict-worktree"
    repo.run_git("worktree", "add", "-q", "-b", "feature", str(worktree), "main")
    (worktree / "f.txt").write_text("feature\n")
    subprocess.run(
        ["git", "-C", str(worktree), "commit", "-qam", "feature change"], check=True
    )
    tip = repo.commit_file("f.txt", "main\n", "main change")
    feature_before = repo.rev_parse("feature")

    result = run_script(
        "git-move", str(worktree), cwd=repo.path, env=repo.env
    )

    assert result.returncode == 1
    assert "cherry-pick stopped" in result.stderr
    assert repo.rev_parse("main") == tip
    assert repo.rev_parse("feature") == feature_before
    assert (Path(worktree) / ".git").exists()
    cherry_pick_head = repo.run_git(
        "-C", str(worktree), "rev-parse", "--verify", "CHERRY_PICK_HEAD", check=False
    )
    assert cherry_pick_head.returncode == 0


@pytest.mark.parametrize("args", [(), ("main", "other", "extra")])
def test_usage_errors_exit_two(git_repo, run_script, args) -> None:
    """Missing or excessive arguments produce a usage error."""
    repo = git_repo
    repo.commit_file("base.txt", "base\n", "base")

    result = run_script("git-move", *args, cwd=repo.path, env=repo.env)

    assert result.returncode == 2
    assert "usage:" in result.stderr


def test_refuses_detached_source_head(git_repo, run_script) -> None:
    """Moving from a detached HEAD is refused."""
    repo = git_repo
    base = repo.commit_file("base.txt", "base\n", "base")
    repo.commit_file("tip.txt", "tip\n", "tip")
    tip = repo.rev_parse()
    repo.run_git("checkout", "-q", "--detach")

    result = run_script("git-move", "main", cwd=repo.path, env=repo.env)

    assert result.returncode == 1
    assert "detached HEAD" in result.stderr
    assert repo.rev_parse() == tip
    assert repo.rev_parse("main") == tip
    assert base != tip
