#!/usr/bin/env pytest
"""Integration tests for git-merge-or-rebase."""

from __future__ import annotations

import shlex
import shutil
from pathlib import Path

import pytest


def worktree_count(repo) -> int:
    """Return the number of registered worktrees."""
    return sum(line.startswith("worktree ") for line in repo.output("worktree", "list", "--porcelain").splitlines())


def unmerged(repo, path: str) -> bool:
    """Return whether *path* has unmerged index entries."""
    return bool(repo.output("ls-files", "-u", "--", path))


def test_fast_forward_merge_wins(git_repo, run_script) -> None:
    """A clean fast-forward is applied without a merge commit."""
    repo = git_repo
    repo.commit_file("base.txt", "base\n", "base")
    repo.run_git("checkout", "-q", "-b", "target")
    target = repo.commit_file("target.txt", "target\n", "target")
    repo.run_git("checkout", "-q", "main")

    result = run_script("git-merge-or-rebase", "target", "--no-fetch", cwd=repo.path, env=repo.env)

    assert result.returncode == 0, result.stderr
    assert "Merge applies cleanly" in result.stdout
    assert repo.rev_parse() == target
    assert len(repo.output("rev-list", "--parents", "-n", "1", "HEAD").split()) == 2
    assert worktree_count(repo) == 1
    repo.assert_no_transient_state()


def test_clean_divergent_merge_wins(git_repo, run_script) -> None:
    """A divergent but conflict-free merge creates a merge commit."""
    repo = git_repo
    repo.commit_file("base.txt", "base\n", "base")
    repo.run_git("checkout", "-q", "-b", "target")
    repo.commit_file("target.txt", "target\n", "target")
    repo.run_git("checkout", "-q", "main")
    repo.commit_file("main.txt", "main\n", "main")

    result = run_script("git-merge-or-rebase", "target", "--no-fetch", cwd=repo.path, env=repo.env)

    assert result.returncode == 0, result.stderr
    assert "Merge applies cleanly" in result.stdout
    parents = repo.output("rev-list", "--parents", "-n", "1", "HEAD").split()
    assert len(parents) == 3
    assert repo.run_git("show", "HEAD:target.txt").stdout == "target\n"
    assert repo.run_git("show", "HEAD:main.txt").stdout == "main\n"
    assert worktree_count(repo) == 1
    repo.assert_no_transient_state()


def test_conflicting_merge_but_clean_rebase_chooses_rebase(git_repo, run_script) -> None:
    """A rebase that applies cleanly is preferred over a conflicting merge."""
    repo = git_repo
    repo.commit_file("f.txt", "base\n", "base")
    repo.run_git("checkout", "-q", "-b", "target")
    target = repo.commit_file("f.txt", "A\n", "target A")
    repo.run_git("checkout", "-q", "main")
    repo.commit_file("f.txt", "A\n", "main A")
    repo.commit_file("f.txt", "B\n", "main B")

    result = run_script("git-merge-or-rebase", "target", "--no-fetch", cwd=repo.path, env=repo.env)

    assert result.returncode == 0, result.stderr
    assert "Merge conflicts" in result.stderr
    assert "rebase applies cleanly" in result.stdout
    assert repo.file("f.txt").read_text() == "B\n"
    assert repo.rev_parse("target") == target
    assert repo.run_git("merge-base", "--is-ancestor", "target", "HEAD", check=False).returncode == 0
    for line in repo.output("rev-list", "--parents", "HEAD").splitlines():
        assert len(line.split()) <= 2
    assert worktree_count(repo) == 1
    repo.assert_no_transient_state()


@pytest.mark.parametrize(
    ("failed_action", "expected_message"),
    [
        ("remove", "failed to remove scratch worktree"),
        ("prune", "failed to prune stale worktree registrations"),
    ],
)
def test_rebase_cleanup_failures_are_reported_without_failing_rebase(
    git_repo, run_script, tmp_path: Path, failed_action: str, expected_message: str
) -> None:
    """Cleanup command failures are diagnosed without changing the rebase result."""
    repo = git_repo
    repo.commit_file("f.txt", "base\n", "base")
    repo.run_git("checkout", "-q", "-b", "target")
    repo.commit_file("f.txt", "A\n", "target A")
    repo.run_git("checkout", "-q", "main")
    repo.commit_file("f.txt", "A\n", "main A")
    repo.commit_file("f.txt", "B\n", "main B")

    real_git = shutil.which("git")
    assert real_git is not None
    fake_bin = tmp_path / "fake-bin"
    fake_bin.mkdir()
    fake_git = fake_bin / "git"
    fake_git.write_text(
        "#!/bin/sh\n"
        'if [ "$FAIL_WORKTREE_ACTION" = "remove" ] && '
        '[ "$1" = "worktree" ] && [ "$2" = "remove" ]; then\n'
        '  echo "simulated worktree remove failure" >&2\n'
        "  exit 1\n"
        "fi\n"
        'if [ "$FAIL_WORKTREE_ACTION" = "prune" ] && '
        '[ "$1" = "worktree" ] && [ "$2" = "prune" ]; then\n'
        '  echo "simulated worktree prune failure" >&2\n'
        "  exit 1\n"
        "fi\n"
        f'exec {shlex.quote(real_git)} "$@"\n'
    )
    fake_git.chmod(0o755)
    env = repo.env
    env["FAIL_WORKTREE_ACTION"] = failed_action
    env["PATH"] = f"{fake_bin}:{env['PATH']}"

    result = run_script(
        "git-merge-or-rebase", "target", "--no-fetch", cwd=repo.path, env=env
    )

    assert result.returncode == 0, result.stderr
    assert expected_message in result.stderr
    assert worktree_count(repo) == 1
    assert repo.file("f.txt").read_text() == "B\n"


def test_both_conflict_falls_back_to_merge_with_no_imerge(git_repo, run_script) -> None:
    """--no-imerge runs a plain merge that stops on the conflict."""
    repo = git_repo
    repo.commit_file("f.txt", "base\n", "base")
    repo.run_git("checkout", "-q", "-b", "target")
    repo.commit_file("f.txt", "target\n", "target")
    repo.run_git("checkout", "-q", "main")
    repo.commit_file("f.txt", "main\n", "main")

    result = run_script(
        "git-merge-or-rebase",
        "target",
        "--no-fetch",
        "--no-imerge",
        cwd=repo.path,
        env=repo.env,
    )

    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert "Both merge and rebase conflict" in output
    assert "Resolve the conflicts" in result.stderr
    assert repo.git_path("MERGE_HEAD").exists()
    assert unmerged(repo, "f.txt")
    assert worktree_count(repo) == 1

    repo.run_git("merge", "--abort")
    repo.assert_no_transient_state()


def test_no_fetch_does_not_contact_a_remote(git_repo, run_script) -> None:
    """--no-fetch resolves an existing remote-tracking ref without fetching."""
    repo = git_repo
    repo.commit_file("base.txt", "base\n", "base")
    repo.run_git("checkout", "-q", "-b", "target")
    target = repo.commit_file("target.txt", "target\n", "target")
    repo.run_git("checkout", "-q", "main")
    repo.run_git("update-ref", "refs/remotes/origin/main", target)
    repo.run_git("remote", "add", "origin", "file:///nonexistent/opencode-missing-repo")

    result = run_script("git-merge-or-rebase", "origin/main", "--no-fetch", cwd=repo.path, env=repo.env)

    assert result.returncode == 0, result.stderr
    assert "Fetching" not in result.stdout
    assert "Fetching" not in result.stderr
    assert repo.rev_parse() == target
    repo.assert_no_transient_state()


def test_outside_a_work_tree_exits_non_zero(git_repo, run_script, tmp_path: Path) -> None:
    """Running outside a repository is refused before any git operation."""
    outside = tmp_path.parent / f"{tmp_path.name}-outside"
    outside.mkdir(exist_ok=True)

    result = run_script("git-merge-or-rebase", "main", cwd=outside, env=git_repo.env)

    assert result.returncode != 0
    assert "not inside a git work tree" in result.stderr
