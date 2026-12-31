#!/usr/bin/env pytest
"""Integration tests for git-branch-review."""

from __future__ import annotations

import shlex
from pathlib import Path


def create_review_branch(repo) -> None:
    """Create one local branch that is not merged into main."""
    repo.commit_file("base.txt", "base\n", "base")
    repo.run_git("checkout", "-q", "-b", "feature")
    repo.commit_file("feature.txt", "feature\n", "feature")
    repo.run_git("checkout", "-q", "main")


def test_default_hides_branch_diff(git_repo, run_script) -> None:
    """The default review shows branch metadata without a diff."""
    create_review_branch(git_repo)

    result = run_script(
        "git-branch-review",
        "main",
        cwd=git_repo.path,
        env=git_repo.env,
        input="s\n",
    )

    assert result.returncode == 0, result.stderr
    assert "feature" in result.stdout
    assert "feature.txt" not in result.stdout
    assert "diff --git" not in result.stdout


def test_single_verbose_level_shows_diff_stats(git_repo, run_script) -> None:
    """-v shows the changed-file statistics without the patch."""
    create_review_branch(git_repo)

    result = run_script(
        "git-branch-review",
        "-v",
        "main",
        cwd=git_repo.path,
        env=git_repo.env,
        input="s\n",
    )

    assert result.returncode == 0, result.stderr
    assert "feature.txt |" in result.stdout
    assert "diff --git" not in result.stdout
    assert "+feature" not in result.stdout


def test_double_verbose_level_shows_stats_and_patch(git_repo, run_script) -> None:
    """-vv restores the full stat-and-patch review."""
    create_review_branch(git_repo)

    result = run_script(
        "git-branch-review",
        "-vv",
        "main",
        cwd=git_repo.path,
        env=git_repo.env,
        input="s\n",
    )

    assert result.returncode == 0, result.stderr
    assert "feature.txt |" in result.stdout
    assert "diff --git a/feature.txt b/feature.txt" in result.stdout
    assert "+feature" in result.stdout


def test_dry_run_keeps_listing_output_and_skips_diff(git_repo, run_script) -> None:
    """--dry-run keeps its branch listing regardless of verbosity."""
    create_review_branch(git_repo)

    result = run_script(
        "git-branch-review",
        "--dry-run",
        "-vv",
        "main",
        cwd=git_repo.path,
        env=git_repo.env,
    )

    assert result.returncode == 0, result.stderr
    assert "Local branches not merged into main (1)" in result.stdout
    assert "BRANCH" in result.stdout
    assert "feature" in result.stdout
    assert "feature.txt" not in result.stdout
    assert "diff --git" not in result.stdout


def test_yes_deletes_without_prompt_or_pager(git_repo, run_script, tmp_path: Path) -> None:
    """--yes deletes without input and disables the pager for verbose review."""
    create_review_branch(git_repo)
    pager_marker = tmp_path / "pager-invoked"
    pager = tmp_path / "pager"
    pager.write_text(
        "#!/bin/sh\n"
        f"printf invoked > {shlex.quote(str(pager_marker))}\n"
        "cat\n"
    )
    pager.chmod(0o755)
    env = git_repo.env
    env["GIT_PAGER"] = str(pager)

    result = run_script(
        "git-branch-review",
        "--yes",
        "-vv",
        "main",
        cwd=git_repo.path,
        env=env,
    )

    assert result.returncode == 0, result.stderr
    assert "Deleted feature" in result.stdout
    assert git_repo.output("branch", "--list", "feature") == ""
    assert not pager_marker.exists()


def test_help_documents_verbosity_modes(git_repo, run_script) -> None:
    """Help names the default, stats, and full review modes."""
    result = run_script(
        "git-branch-review",
        "--help",
        cwd=git_repo.path,
        env=git_repo.env,
    )

    assert result.returncode == 0
    assert "By default, branch diffs are hidden" in result.stdout
    assert "-v          Show diff stats" in result.stdout
    assert "-vv         Show diff stats and the full patch" in result.stdout
