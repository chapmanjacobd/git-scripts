# 0BSD (BSD Zero Clause)

"""Tests for git-samelog failure and binary-diff handling."""

from __future__ import annotations

import pytest


def test_diffstat_failure_is_not_reported_as_zero(
    load_script, git_repo
) -> None:
    """A failed diffstat calculation raises instead of returning +0/-0."""
    samelog = load_script("git-samelog")
    git_repo.commit_file("file.txt", "content\n", "base")

    with pytest.raises(samelog.Failure, match="git diff failed"):
        samelog.diffstat("HEAD", "not-a-tree")


def test_binary_diffstat_preserves_dash_counts(load_script, git_repo) -> None:
    """Binary numstat rows remain intentionally excluded from line counts."""
    samelog = load_script("git-samelog")
    old = git_repo.commit_file("file.bin", b"\x00old\n", "old")
    new = git_repo.commit_file("file.bin", b"\x00new\n", "new")

    assert samelog.diffstat(old, new) == "+0/-0"
