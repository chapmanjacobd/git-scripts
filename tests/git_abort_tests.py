#!/usr/bin/env pytest
"""Integration tests for git-abort."""

from __future__ import annotations

import subprocess
from pathlib import Path

from conftest import GitRepo

MARKERS = (
    "rebase-merge",
    "rebase-apply",
    "sequencer",
    "CHERRY_PICK_HEAD",
    "REVERT_HEAD",
    "MERGE_HEAD",
    "AUTO_MERGE",
)


def operation_markers(repo: GitRepo) -> list[str]:
    """Return operation markers currently present in *repo*."""
    git_dir = repo.git_dir()
    return [marker for marker in MARKERS if (git_dir / marker).exists()]


def run_abort(
    run_script, repo: GitRepo, *, cwd: Path | None = None
) -> subprocess.CompletedProcess[str]:
    """Run git-abort in *repo* or a linked worktree."""
    return run_script(
        "git-abort",
        cwd=cwd or repo.path,
        env=repo.env,
    )


def assert_aborted(
    result: subprocess.CompletedProcess[str], repo: GitRepo, head: str
) -> None:
    """Assert that git-abort restored a clean repository."""
    assert result.returncode == 0, result.stderr
    assert repo.rev_parse() == head
    assert repo.output("status", "--short") == ""
    assert operation_markers(repo) == []


def conflicting_branches(repo: GitRepo) -> tuple[str, str]:
    """Create conflicting changes on main and another branch."""
    repo.commit_file("f.txt", "base\n", "base")
    repo.run_git("checkout", "-q", "-b", "other")
    other = repo.commit_file("f.txt", "other\n", "other change")
    repo.run_git("checkout", "-q", "main")
    head = repo.commit_file("f.txt", "main\n", "main change")
    return head, other


def make_am_conflict(repo: GitRepo) -> str:
    """Start a conflicting git am and return the original HEAD."""
    repo.commit_file("f.txt", "base\n", "base")
    repo.run_git("checkout", "-q", "-b", "other")
    other = repo.commit_file("f.txt", "other\n", "other change")
    patch = repo.run_git("format-patch", "-1", "--stdout", other).stdout
    repo.run_git("checkout", "-q", "main")
    head = repo.commit_file("f.txt", "main\n", "main change")

    result = repo.run_git("am", input=patch, check=False)
    assert result.returncode != 0
    assert (repo.git_path("rebase-apply") / "applying").exists()
    return head


def make_cherry_pick_sequence_conflict(repo: GitRepo) -> str:
    """Start a conflicting cherry-pick sequence."""
    repo.commit_file("f.txt", "base\n", "base")
    repo.commit_file("g.txt", "base\n", "base g")
    repo.run_git("checkout", "-q", "-b", "other")
    first = repo.commit_file("g.txt", "one\n", "one")
    second = repo.commit_file("f.txt", "two\n", "two")
    repo.run_git("checkout", "-q", "main")
    head = repo.commit_file("f.txt", "main\n", "main change")

    result = repo.run_git("cherry-pick", first, second, check=False)
    assert result.returncode != 0
    assert "sequencer" in operation_markers(repo)
    assert "CHERRY_PICK_HEAD" in operation_markers(repo)
    return head


def make_revert_sequence_conflict(repo: GitRepo) -> str:
    """Start a conflicting multi-commit revert."""
    repo.commit_file("f.txt", "base\n", "base")
    repo.commit_file("f.txt", "one\n", "one")
    repo.commit_file("f.txt", "two\n", "two")
    head = repo.commit_file("f.txt", "three\n", "three")

    result = repo.run_git("revert", "--no-edit", "HEAD~2", "HEAD", check=False)
    assert result.returncode != 0
    assert "sequencer" in operation_markers(repo)
    assert "REVERT_HEAD" in operation_markers(repo)
    return head


def test_abort_merge_restores_head_and_tree(git_repo, run_script) -> None:
    """A conflicted merge is aborted back to its original commit."""
    repo = git_repo
    head, other = conflicting_branches(repo)
    repo.run_git("merge", other, check=False)
    assert "MERGE_HEAD" in operation_markers(repo)

    result = run_abort(run_script, repo)

    assert_aborted(result, repo, head)
    assert repo.file("f.txt").read_text() == "main\n"


def test_abort_rebase_merge_backend(git_repo, run_script) -> None:
    """A merge-backend rebase is aborted back to its original commit."""
    repo = git_repo
    head, other = conflicting_branches(repo)
    repo.run_git("rebase", "--merge", other, check=False)
    assert "rebase-merge" in operation_markers(repo)

    result = run_abort(run_script, repo)

    assert_aborted(result, repo, head)
    assert repo.file("f.txt").read_text() == "main\n"


def test_abort_rebase_apply_backend(git_repo, run_script) -> None:
    """An apply-backend rebase is not mistaken for git am."""
    repo = git_repo
    head, other = conflicting_branches(repo)
    repo.run_git("rebase", "--apply", other, check=False)
    assert "rebase-apply" in operation_markers(repo)
    assert not (repo.git_path("rebase-apply") / "applying").exists()

    result = run_abort(run_script, repo)

    assert_aborted(result, repo, head)
    assert repo.file("f.txt").read_text() == "main\n"


def test_abort_am_restores_head_and_tree(git_repo, run_script) -> None:
    """A conflicted git am is aborted back to its original commit."""
    repo = git_repo
    head = make_am_conflict(repo)

    result = run_abort(run_script, repo)

    assert_aborted(result, repo, head)
    assert repo.file("f.txt").read_text() == "main\n"


def test_abort_cherry_pick_sequence(git_repo, run_script) -> None:
    """A cherry-pick sequence is aborted after its first commit was recorded."""
    repo = git_repo
    head = make_cherry_pick_sequence_conflict(repo)

    result = run_abort(run_script, repo)

    assert_aborted(result, repo, head)
    assert repo.file("f.txt").read_text() == "main\n"


def test_abort_revert_sequence(git_repo, run_script) -> None:
    """A conflicted revert sequence is aborted back to its original commit."""
    repo = git_repo
    head = make_revert_sequence_conflict(repo)

    result = run_abort(run_script, repo)

    assert_aborted(result, repo, head)
    assert repo.file("f.txt").read_text() == "three\n"


def test_abort_merge_in_linked_worktree(git_repo, run_script) -> None:
    """A linked worktree aborts its own merge without changing the main checkout."""
    repo = git_repo
    repo.commit_file("f.txt", "base\n", "base")
    repo.run_git("checkout", "-q", "-b", "other")
    other = repo.commit_file("f.txt", "other\n", "other change")
    repo.run_git("checkout", "-q", "main")
    main_head = repo.rev_parse()

    worktree_path = repo.path.parent / f"{repo.path.name}-linked"
    repo.run_git("worktree", "add", "-q", "-b", "linked", str(worktree_path), "main")
    linked = GitRepo(worktree_path)
    try:
        linked_head = linked.commit_file("f.txt", "linked\n", "linked change")
        linked.run_git("merge", other, check=False)
        assert "MERGE_HEAD" in operation_markers(linked)

        result = run_abort(run_script, repo, cwd=worktree_path)

        assert_aborted(result, linked, linked_head)
        assert repo.rev_parse() == main_head
        assert repo.file("f.txt").read_text() == "base\n"
    finally:
        if worktree_path.exists():
            repo.run_git("worktree", "remove", "--force", str(worktree_path))


def test_abort_with_no_operation_is_a_no_op(git_repo, run_script) -> None:
    """Without an operation in progress, git-abort reports failure and changes nothing."""
    repo = git_repo
    head = repo.commit_file("f.txt", "base\n", "base")

    result = run_abort(run_script, repo)

    assert result.returncode == 1
    assert "no rebase, am, revert, cherry-pick, or merge in progress" in result.stderr
    assert repo.rev_parse() == head
    assert repo.output("status", "--short") == ""
    assert operation_markers(repo) == []


