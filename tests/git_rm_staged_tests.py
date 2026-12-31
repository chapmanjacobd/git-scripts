#!/usr/bin/env pytest
# 0BSD (BSD Zero Clause)

"""Tests for git-rm-staged."""

from __future__ import annotations


def test_default_stashes_staged_changes_only(git_repo, run_script) -> None:
    """The default preserves unrelated work and creates a recoverable stash."""
    repo = git_repo
    repo.commit_file("staged.txt", "base\n", "base")
    repo.commit_file("unstaged.txt", "base\n", "base")

    repo.file("staged.txt").write_text("staged\n")
    repo.run_git("add", "staged.txt")
    repo.file("unstaged.txt").write_text("keep\n")
    repo.file("untracked.txt").write_text("untracked\n")

    result = run_script("git-rm-staged", cwd=repo.path, env=repo.env)

    assert result.returncode == 0, result.stderr
    assert repo.file("staged.txt").read_text() == "base\n"
    assert repo.file("unstaged.txt").read_text() == "keep\n"
    assert repo.file("untracked.txt").read_text() == "untracked\n"
    assert repo.run_git("status", "--short").stdout.rstrip("\n") == (
        " M unstaged.txt\n?? untracked.txt"
    )
    assert len(repo.stash_entries()) == 1
    assert repo.output("stash", "show", "--format=", "--name-only") == "staged.txt"

    repo.run_git("stash", "pop", "--index")
    assert repo.file("staged.txt").read_text() == "staged\n"
    assert repo.output("diff", "--cached", "--name-only") == "staged.txt"


def test_default_preserves_a_non_overlapping_partial_staging(
    git_repo, run_script
) -> None:
    """Only the staged hunk is stashed when a file also has separate work."""
    repo = git_repo
    original = "one\ntwo\nthree\nfour\nfive\nsix\nseven\neight\n"
    repo.commit_file("f.txt", original, "base")

    repo.file("f.txt").write_text("ONE\ntwo\nthree\nfour\nfive\nsix\nseven\neight\n")
    repo.run_git("add", "f.txt")
    repo.file("f.txt").write_text("ONE\ntwo\nthree\nfour\nfive\nsix\nseven\nEIGHT\n")

    result = run_script("git-rm-staged", cwd=repo.path, env=repo.env)

    assert result.returncode == 0, result.stderr
    assert repo.file("f.txt").read_text() == (
        "one\ntwo\nthree\nfour\nfive\nsix\nseven\nEIGHT\n"
    )
    assert repo.run_git("status", "--short").stdout.rstrip("\n") == " M f.txt"
    assert repo.output("stash", "show", "--format=", "--name-only") == "f.txt"


def test_default_preserves_an_existing_stash(git_repo, run_script) -> None:
    """Adding a staged stash does not replace an existing stash entry."""
    repo = git_repo
    repo.commit_file("old.txt", "old\n", "old")
    repo.commit_file("new.txt", "old\n", "new")

    repo.file("old.txt").write_text("existing stash\n")
    repo.run_git("stash", "push", "-m", "existing")
    repo.file("new.txt").write_text("new staged\n")
    repo.run_git("add", "new.txt")

    result = run_script("git-rm-staged", cwd=repo.path, env=repo.env)

    assert result.returncode == 0, result.stderr
    entries = repo.stash_entries()
    assert len(entries) == 2
    assert "git-rm-staged" in entries[0]
    assert "existing" in entries[1]
    assert repo.output("stash", "show", "--format=", "--name-only", "stash@{1}") == (
        "old.txt"
    )


def test_binary_staged_changes_are_recoverable(git_repo, run_script) -> None:
    """Binary staged changes are stashed without being treated as text."""
    repo = git_repo
    repo.commit_file("f.bin", b"\x00\x01base", "base")
    repo.file("f.bin").write_bytes(b"\x00\x02staged")
    repo.run_git("add", "f.bin")

    result = run_script("git-rm-staged", cwd=repo.path, env=repo.env)

    assert result.returncode == 0, result.stderr
    assert repo.file("f.bin").read_bytes() == b"\x00\x01base"
    assert "GIT binary patch" in repo.run_git("stash", "show", "--binary", "-p").stdout


def test_no_staged_changes_is_a_successful_noop(git_repo, run_script) -> None:
    """Unstaged and untracked work are untouched when there is nothing staged."""
    repo = git_repo
    repo.commit_file("f.txt", "base\n", "base")
    repo.file("f.txt").write_text("unstaged\n")
    repo.file("untracked.txt").write_text("untracked\n")

    result = run_script("git-rm-staged", cwd=repo.path, env=repo.env)

    assert result.returncode == 0
    assert "no staged changes" in result.stderr
    assert repo.stash_entries() == []
    assert repo.file("f.txt").read_text() == "unstaged\n"
    assert repo.file("untracked.txt").read_text() == "untracked\n"


def test_unstage_leaves_worktree_content_unchanged(git_repo, run_script) -> None:
    """--unstage removes staged status without changing any file content."""
    repo = git_repo
    repo.commit_file("f.txt", "one\ntwo\nthree\nfour\n", "base")
    content = "ONE\ntwo\nthree\nFOUR\n"
    repo.file("f.txt").write_text("ONE\ntwo\nthree\nfour\n")
    repo.run_git("add", "f.txt")
    repo.file("f.txt").write_text(content)

    result = run_script("git-rm-staged", "--unstage", cwd=repo.path, env=repo.env)

    assert result.returncode == 0, result.stderr
    assert repo.file("f.txt").read_text() == content
    assert repo.output("diff", "--cached", "--name-only") == ""
    assert repo.output("diff", "--name-only") == "f.txt"


def test_discard_removes_staged_changes_only(git_repo, run_script) -> None:
    """--discard removes staged content while preserving other work."""
    repo = git_repo
    repo.commit_file("staged.txt", "base\n", "base")
    repo.commit_file("unstaged.txt", "base\n", "base")

    repo.file("staged.txt").write_text("discard\n")
    repo.run_git("add", "staged.txt")
    repo.file("unstaged.txt").write_text("keep\n")
    repo.file("untracked.txt").write_text("untracked\n")

    result = run_script("git-rm-staged", "--discard", cwd=repo.path, env=repo.env)

    assert result.returncode == 0, result.stderr
    assert repo.file("staged.txt").read_text() == "base\n"
    assert repo.file("unstaged.txt").read_text() == "keep\n"
    assert repo.file("untracked.txt").read_text() == "untracked\n"
    assert repo.run_git("status", "--short").stdout.rstrip("\n") == (
        " M unstaged.txt\n?? untracked.txt"
    )
    assert repo.stash_entries() == []


def test_modes_are_mutually_exclusive(git_repo, run_script) -> None:
    """The destructive modes cannot be selected together."""
    result = run_script(
        "git-rm-staged",
        "--unstage",
        "--discard",
        cwd=git_repo.path,
        env=git_repo.env,
    )

    assert result.returncode == 2
    assert "not allowed with argument" in result.stderr


def test_paths_are_rejected(git_repo, run_script) -> None:
    """The command operates on all staged changes, not a path selection."""
    result = run_script("git-rm-staged", "f.txt", cwd=git_repo.path, env=git_repo.env)

    assert result.returncode == 2
    assert "unrecognized arguments" in result.stderr


def test_git_failures_are_reported(run_script, tmp_path) -> None:
    """A Git failure returns nonzero and keeps Git's diagnostic."""
    result = run_script("git-rm-staged", cwd=tmp_path)

    assert result.returncode != 0
    assert "not a git repository" in result.stderr


def test_help_describes_the_modes(run_script, git_repo) -> None:
    """Help names the safe default and both explicit modes."""
    result = run_script("git-rm-staged", "--help", cwd=git_repo.path, env=git_repo.env)

    assert result.returncode == 0
    assert "--unstage" in result.stdout
    assert "--discard" in result.stdout
    assert "saved" in result.stdout
    assert "stash" in result.stdout
