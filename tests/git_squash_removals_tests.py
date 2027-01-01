#!/usr/bin/env pytest
# 0BSD (BSD Zero Clause)

"""Tests for git-squash-removals."""

from __future__ import annotations

import pytest


@pytest.fixture
def sr(load_script):
    """Load git-squash-removals once for a test."""
    return load_script("git-squash-removals", "git_squash_removals")


def subjects(repo) -> list[str]:
    """Return the commit subjects on HEAD, oldest first."""
    return repo.output("log", "--reverse", "--format=%s").splitlines()


def test_folds_a_pure_deletion_hunk_into_the_earlier_commit(sr, git_repo, capsys) -> None:
    """A later deletion is removed from the commit that added the line."""
    repo = git_repo
    base = repo.commit_file("f.txt", "one\nkeep\nthree\n", "base")
    repo.commit_file("f.txt", "one\nadded\nkeep\nthree\nextra\n", "add feature")
    repo.commit_file("f.txt", "one\nkeep\nthree\nextra\n", "remove added")
    original_head = repo.rev_parse()

    assert sr.main([base, "--apply", "--yes"]) == 0

    assert subjects(repo) == ["base", "add feature"]
    assert repo.file("f.txt").read_text() == "one\nkeep\nthree\nextra\n"
    assert repo.run_git("show", "HEAD^:f.txt").stdout == "one\nkeep\nthree\n"
    assert repo.output("status", "--porcelain") == ""
    assert repo.output("branch", "--list", "backup/squash-removals-*").strip() != ""
    assert f"Rewrote {original_head[:7]} ->" in capsys.readouterr().out
    repo.assert_no_transient_state()


def test_rewrites_history_across_an_intervening_context_change(sr, git_repo) -> None:
    """The later removal is folded without conflicting with a middle commit."""
    repo = git_repo
    base = repo.commit_file("f.txt", "a\nb\nc\n", "base")
    repo.commit_file("f.txt", "a\nb\nADD\nc\nKEEP\n", "add lines")
    repo.commit_file("f.txt", "a\nb\nADD\nC\nKEEP\n", "change c")
    repo.commit_file("f.txt", "a\nb\nC\nKEEP\n", "remove ADD")

    assert sr.main([base, "--apply", "--yes"]) == 0

    assert subjects(repo) == ["base", "add lines", "change c"]
    assert repo.file("f.txt").read_text() == "a\nb\nC\nKEEP\n"
    assert repo.run_git("show", "HEAD^:f.txt").stdout == "a\nb\nc\nKEEP\n"
    assert repo.run_git("show", "HEAD~2:f.txt").stdout == "a\nb\nc\n"
    assert repo.output("status", "--porcelain") == ""
    repo.assert_no_transient_state()


def test_erases_a_file_created_and_deleted_inside_the_range(sr, git_repo) -> None:
    """Registering, editing, then deleting a new file leaves no history trace."""
    repo = git_repo
    base = repo.commit_file("base.txt", "base\n", "base")
    repo.commit_file("keep.txt", "keep\n", "add keep")
    repo.commit_file("gone.txt", "alpha\n", "add gone")
    repo.commit_file("gone.txt", "alpha\nbeta\n", "extend gone")
    repo.run_git("rm", "-q", "gone.txt")
    repo.run_git("commit", "-m", "remove gone")

    assert sr.main([base, "--apply", "--yes"]) == 0

    assert subjects(repo) == ["base", "add keep"]
    assert repo.file("keep.txt").read_text() == "keep\n"
    assert not repo.file("gone.txt").exists()
    assert repo.output("status", "--porcelain") == ""
    repo.assert_no_transient_state()


def test_does_not_fold_deletion_of_a_file_from_before_base(sr, git_repo, capsys) -> None:
    """A pre-existing file's later deletion stays in its later commit."""
    repo = git_repo
    base = repo.commit_file("old.txt", "old\n", "base")
    repo.run_git("rm", "-q", "old.txt")
    repo.run_git("commit", "-m", "remove old")

    assert sr.main([base, "--apply", "--yes"]) == 0

    assert subjects(repo) == ["base", "remove old"]
    assert not repo.file("old.txt").exists()
    out = capsys.readouterr().out
    assert "No later removal hunks to fold." in out
    assert "existed before the base commit" in out


def test_skips_a_deletion_hunk_owned_by_multiple_commits(
    sr, git_repo, capsys
) -> None:
    """Mixed-owner deletion hunks are reported instead of guessed."""
    repo = git_repo
    base = repo.commit_file("f.txt", "keep\n", "base")
    repo.commit_file("f.txt", "keep\nalpha\n", "add alpha")
    repo.commit_file("f.txt", "keep\nalpha\nbeta\n", "add beta")
    repo.commit_file("f.txt", "keep\n", "remove both")

    assert sr.main([base, "--apply", "--yes"]) == 0

    assert subjects(repo) == ["base", "add alpha", "add beta", "remove both"]
    assert repo.file("f.txt").read_text() == "keep\n"
    out = capsys.readouterr().out
    assert "No later removal hunks to fold." in out
    assert "deleted lines come from 2 different commits" in out


def test_does_not_fold_a_replacement_hunk(sr, git_repo, capsys) -> None:
    """A later replacement is not a removal-only hunk and is left alone."""
    repo = git_repo
    base = repo.commit_file("f.txt", "one\n", "base")
    repo.commit_file("f.txt", "one\ntwo\nkeep\n", "add lines")
    repo.commit_file("f.txt", "one\nTWO\nkeep\n", "replace two")

    assert sr.main([base, "--apply", "--yes"]) == 0

    assert subjects(repo) == ["base", "add lines", "replace two"]
    assert repo.file("f.txt").read_text() == "one\nTWO\nkeep\n"
    out = capsys.readouterr().out
    assert "No later removal hunks to fold." in out
    assert "Skipped" not in out


def test_dry_run_is_the_default(sr, git_repo, capsys) -> None:
    """Without --apply the plan is printed and history is untouched."""
    repo = git_repo
    base = repo.commit_file("f.txt", "one\n", "base")
    repo.commit_file("f.txt", "one\nextra\n", "add extra")
    repo.commit_file("f.txt", "one\nadded\nextra\n", "add added")
    head = repo.commit_file("f.txt", "one\nextra\n", "remove added")

    assert sr.main([base]) == 0

    assert repo.rev_parse() == head
    assert subjects(repo) == ["base", "add extra", "add added", "remove added"]
    out = capsys.readouterr().out
    assert "Removal hunks: 1 commit(s), 1 file(s), 1 hunk(s), 1 line(s)" in out
    assert "Dry run; no changes made." in out


def test_folds_deletion_of_a_modified_line(sr, git_repo) -> None:
    """Deleting a line that replaced an older line removes the replacement."""
    repo = git_repo
    base = repo.commit_file("f.txt", "old\nkeep\n", "base")
    repo.commit_file("f.txt", "new\nkeep\n", "change old")
    repo.commit_file("f.txt", "keep\n", "remove new")

    assert sr.main([base, "--apply", "--yes"]) == 0

    assert subjects(repo) == ["base", "change old"]
    assert repo.file("f.txt").read_text() == "keep\n"
    assert repo.run_git("show", "HEAD^:f.txt").stdout == "old\nkeep\n"
    assert repo.output("status", "--porcelain") == ""


def test_folds_repeated_create_and_delete_pairs(sr, git_repo) -> None:
    """Each same-path creation/deletion pair folds independently."""
    repo = git_repo
    base = repo.commit_file("base.txt", "base\n", "base")
    repo.commit_file("keep.txt", "keep\n", "add keep")
    repo.commit_file("gone.txt", "one\n", "create gone")
    repo.run_git("rm", "-q", "gone.txt")
    repo.run_git("commit", "-m", "delete gone")
    repo.commit_file("gone.txt", "two\n", "recreate gone")
    repo.run_git("rm", "-q", "gone.txt")
    repo.run_git("commit", "-m", "delete gone again")

    assert sr.main([base, "--apply", "--yes"]) == 0

    assert subjects(repo) == ["base", "add keep"]
    assert repo.file("keep.txt").read_text() == "keep\n"
    assert not repo.file("gone.txt").exists()
    assert repo.output("status", "--porcelain") == ""


def test_folds_several_removals_into_the_same_owner(sr, git_repo) -> None:
    """Multiple later deletions fold into one commit before it is dropped."""
    repo = git_repo
    base = repo.commit_file("f.txt", "base\n", "base")
    repo.commit_file("f.txt", "base\nx\ny\n", "add x and y")
    repo.commit_file("f.txt", "base\ny\n", "remove x")
    repo.commit_file("f.txt", "base\n", "remove y")

    assert sr.main([base, "--apply", "--yes"]) == 0

    assert subjects(repo) == ["base"]
    assert repo.file("f.txt").read_text() == "base\n"
    assert repo.output("status", "--porcelain") == ""


def test_requires_a_clean_worktree_before_apply(sr, git_repo, capsys) -> None:
    """Tracked changes block the rewrite before any commit is moved."""
    repo = git_repo
    base = repo.commit_file("f.txt", "one\n", "base")
    repo.commit_file("f.txt", "one\nextra\n", "add extra")
    repo.commit_file("f.txt", "one\nadded\nextra\n", "add added")
    repo.commit_file("f.txt", "one\nextra\n", "remove added")
    head = repo.rev_parse()
    repo.file("f.txt").write_text("dirty\n")

    assert sr.main([base, "--apply", "--yes"]) == 1

    assert repo.rev_parse() == head
    assert "worktree has staged or unstaged changes" in capsys.readouterr().err


def test_refuses_merge_commits_in_the_range(sr, git_repo, capsys) -> None:
    """Linear history is required just like squash-fixups."""
    repo = git_repo
    base = repo.commit_file("base.txt", "base\n", "base")
    repo.run_git("checkout", "-q", "-b", "side")
    repo.commit_file("side.txt", "side\n", "side")
    repo.run_git("checkout", "-q", "main")
    repo.commit_file("main.txt", "main\n", "main")
    repo.run_git("merge", "--no-ff", "-m", "merge side", "side")
    head = repo.rev_parse()

    assert sr.main([base, "--apply", "--yes"]) == 1

    assert repo.rev_parse() == head
    assert "merge commit" in capsys.readouterr().err
