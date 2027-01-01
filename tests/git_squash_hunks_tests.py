#!/usr/bin/env pytest
# 0BSD (BSD Zero Clause)

"""Tests for git-squash-hunks."""

from __future__ import annotations

import pytest


@pytest.fixture
def sh(load_script):
    """Load git-squash-hunks once for a test."""
    return load_script("git-squash-hunks", "git_squash_hunks")


def lines_text(count: int = 20) -> str:
    """Return numbered lines for overlap and move tests."""
    return "".join(f"line{number:02d}\n" for number in range(1, count + 1))


def replace_line(path, number: int, text: str) -> None:
    """Replace one 1-based line in *path*."""
    lines = path.read_text().splitlines(keepends=True)
    lines[number - 1] = text + "\n"
    path.write_text("".join(lines))


def subjects(repo) -> list[str]:
    """Return commit subjects on HEAD, oldest first."""
    return repo.output("log", "--reverse", "--format=%s").splitlines()


def test_touching_dry_run_prints_plan_without_rewriting(sh, git_repo, capsys) -> None:
    """--dry-run prints the plan and leaves history untouched."""
    repo = git_repo
    repo.commit_file("lines.txt", lines_text(), "base")
    replace_line(repo.file("lines.txt"), 2, "line02 target")
    repo.run_git("add", "--", "lines.txt")
    repo.run_git("commit", "-m", "target")
    target = repo.rev_parse()
    replace_line(repo.file("lines.txt"), 6, "line06 changed")
    repo.run_git("add", "--", "lines.txt")
    repo.run_git("commit", "-m", "later")
    original_head = repo.rev_parse()

    assert sh.main(["touching", target, "--dry-run"]) == 0

    assert repo.rev_parse() == original_head
    assert subjects(repo) == ["base", "target", "later"]
    out = capsys.readouterr().out
    assert "Touching hunks (1):" in out
    assert "Dry run; no changes made." in out


def test_touching_folds_overlapping_hunks_into_the_target(sh, git_repo) -> None:
    """touching moves a later touching hunk into the target and drops it."""
    repo = git_repo
    repo.commit_file("lines.txt", lines_text(), "base")
    replace_line(repo.file("lines.txt"), 2, "line02 target")
    repo.run_git("add", "--", "lines.txt")
    repo.run_git("commit", "-m", "target")
    target = repo.rev_parse()
    replace_line(repo.file("lines.txt"), 6, "line06 changed")
    repo.run_git("add", "--", "lines.txt")
    repo.run_git("commit", "-m", "later")
    base = repo.rev_parse("HEAD^^")
    original_tree = repo.rev_parse("HEAD^{tree}")

    assert sh.main(["touching", target, "--yes"]) == 0

    assert subjects(repo) == ["base", "target"]
    assert repo.output("log", "--reverse", "--format=%s", f"{base}..HEAD") == "target"
    content = repo.file("lines.txt").read_text()
    assert "line02 target" in content
    assert "line06 changed" in content
    assert repo.rev_parse("HEAD^{tree}") == original_tree
    assert repo.output("branch", "--list", "backup/squash-hunks-*").strip() != ""
    assert repo.output("status", "--porcelain") == ""
    repo.assert_no_transient_state()


def test_moves_folds_an_exact_move_into_the_target(sh, git_repo) -> None:
    """moves folds a deletion and identical later addition into the target."""
    repo = git_repo
    repo.commit_file("lines.txt", lines_text(), "base")
    repo.file("lines.txt").write_text(
        lines_text().replace("line02\n", "line02 MOVED\n")
    )
    repo.run_git("add", "--", "lines.txt")
    repo.run_git("commit", "-m", "target")
    target = repo.rev_parse()
    repo.file("lines.txt").write_text(
        lines_text().replace("line02\n", "") + "line02 MOVED\n"
    )
    repo.run_git("add", "--", "lines.txt")
    repo.run_git("commit", "-m", "move target line")
    base = repo.rev_parse("HEAD^^")
    original_tree = repo.rev_parse("HEAD^{tree}")

    assert sh.main(["moves", target, "--yes"]) == 0

    assert subjects(repo) == ["base", "target"]
    assert repo.output("log", "--reverse", "--format=%s", f"{base}..HEAD") == "target"
    assert repo.file("lines.txt").read_text().endswith("line02 MOVED\n")
    assert repo.rev_parse("HEAD^{tree}") == original_tree
    assert repo.output("status", "--porcelain") == ""


def test_removals_folds_deletion_hunks_across_the_range(sh, git_repo) -> None:
    """removals dispatches to the removal-folding strategy."""
    repo = git_repo
    base = repo.commit_file("f.txt", "one\nkeep\nthree\n", "base")
    repo.commit_file("f.txt", "one\nadded\nkeep\nthree\nextra\n", "add feature")
    repo.commit_file("f.txt", "one\nkeep\nthree\nextra\n", "remove added")
    original_tree = repo.rev_parse("HEAD^{tree}")

    assert sh.main(["removals", base, "--yes"]) == 0

    assert subjects(repo) == ["base", "add feature"]
    assert repo.file("f.txt").read_text() == "one\nkeep\nthree\nextra\n"
    assert repo.rev_parse("HEAD^{tree}") == original_tree
    assert repo.output("status", "--porcelain") == ""


def test_removals_preview_summarizes_totals_and_groups_by_file(
    sh, git_repo, capsys
) -> None:
    """The removal preview counts unique commits, files, hunks, and lines."""
    repo = git_repo
    base = repo.commit_file("base.txt", "base\n", "base")
    repo.commit_file("f.txt", "f-base\nf-added\n", "add f")
    repo.commit_file("g.txt", "g-base\ng-added\n", "add g")
    repo.commit_file("f.txt", "f-base\n", "remove f")
    repo.commit_file("g.txt", "g-base\n", "remove g")

    assert sh.main(["removals", base, "--dry-run"]) == 0

    out = capsys.readouterr().out
    assert "Removal hunks: 2 commit(s), 2 file(s), 2 hunk(s), 2 line(s)" in out
    assert "Commits:" in out
    assert "remove f" in out
    assert "remove g" in out
    assert "Removal hunks by file:" in out
    assert "commits  hunks  lines  path" in out
    assert "1      1      1  f.txt" in out
    assert "1      1      1  g.txt" in out
    assert "2      2      2  total" in out


def test_removals_preview_groups_skipped_hunks_by_reason_and_file(
    sh, git_repo, capsys
) -> None:
    """Skipped hunks report totals and group under their reason and file."""
    repo = git_repo
    base = repo.commit_file("old.txt", "old\n", "base")
    repo.commit_file("f.txt", "keep\n", "add f base")
    repo.commit_file("f.txt", "keep\nalpha\n", "add alpha")
    repo.commit_file("f.txt", "keep\nalpha\nbeta\n", "add beta")
    repo.run_git("rm", "-q", "old.txt")
    repo.run_git("commit", "-m", "remove old")
    repo.commit_file("f.txt", "keep\n", "remove alpha and beta")

    assert sh.main(["removals", base, "--dry-run"]) == 0

    out = capsys.readouterr().out
    assert "Skipped removal hunks: 2 commit(s), 2 file(s), 2 hunk(s), 3 line(s)" in out
    assert "Skipped removal hunks: file existed before the base commit" in out
    assert "Skipped removal hunks: deleted lines come from 2 different commits" in out
    assert "1      1      1  old.txt" in out
    assert "1      1      2  f.txt" in out
    assert out.index("Commits:") < out.index("Skipped removal hunks: 2 commit(s)")


def test_removals_preview_shows_full_diff_for_replacement_hunk(
    sh, git_repo, capsys
) -> None:
    """A replacement hunk touching a deletion is printed first in full."""
    repo = git_repo
    base = repo.commit_file(
        "lines.txt",
        lines_text().replace("line02\n", "two\n"),
        "base",
    )
    repo.commit_file(
        "lines.txt",
        lines_text().replace("line02\n", "TWO\n") + "unrelated added\n",
        "replace two",
    )

    assert sh.main(["removals", base, "--dry-run"]) == 0

    out = capsys.readouterr().out
    assert out.startswith("Diffs touching additions or moves (1):")
    assert "deletion touches addition" in out
    assert "@@ -1,5 +1,5 @@" in out
    assert "-two" in out
    assert "+TWO" in out
    assert "unrelated added" not in out
    assert out.index("Diffs touching additions or moves") < out.index("Commits:")


def test_removals_preview_shows_full_diff_for_move_hunk(
    sh, git_repo, capsys
) -> None:
    """A deletion whose lines are added back elsewhere is shown in full."""
    repo = git_repo
    base = repo.commit_file(
        "lines.txt",
        lines_text().replace("line02\n", "line02 moved\n"),
        "base",
    )
    repo.file("lines.txt").write_text(
        "line01\n" + "".join(f"line{number:02d}\n" for number in range(3, 21))
        + "line02 moved\n"
    )
    repo.run_git("add", "--", "lines.txt")
    repo.run_git("commit", "-m", "move line")

    assert sh.main(["removals", base, "--dry-run"]) == 0

    out = capsys.readouterr().out
    assert "Diffs touching additions or moves (1):" in out
    assert "deletion touches move" in out
    assert "-line02 moved" in out
    assert "+line02 moved" in out
