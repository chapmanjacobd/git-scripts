#!/usr/bin/env pytest
# 0BSD (BSD Zero Clause)

"""Tests for git-sample-files."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import GitRepo

SCRIPT = Path(__file__).resolve().parent.parent / "git-sample-files"


def write_ignore_config(patterns: str) -> Path:
    """Write the shared review-ignore config under XDG_CONFIG_HOME."""
    path = Path(os.environ["XDG_CONFIG_HOME"]) / "git" / "review-ignore"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(patterns, encoding="utf-8")
    return path


def sample(
    repo: GitRepo,
    *args: str,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run git-sample-files in *repo* and return the completed process."""
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=cwd or repo.path,
        text=True,
        capture_output=True,
        check=False,
    )


def sampled_paths(repo: GitRepo, *args: str, cwd: Path | None = None) -> list[str]:
    """Run the command successfully and return its stdout path list."""
    result = sample(repo, *args, cwd=cwd)
    assert result.returncode == 0, result.stderr
    return result.stdout.splitlines()


def test_legacy_json_seen_state_is_migrated(git_repo: GitRepo) -> None:
    """An old seen.json file is imported into SQLite and removed."""
    git_repo.commit_file("a.py", "x = 1\n", "a")
    git_repo.commit_file("b.py", "x = 2\n", "b")
    legacy = git_repo.git_dir() / "git-sample-files" / "seen.json"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_text(json.dumps({"version": 1, "seen": ["a.py"]}))

    assert sampled_paths(git_repo, "--count=10") == ["b.py"]

    assert not legacy.exists()
    with sqlite3.connect(git_repo.git_dir() / "git-sample-files" / "state.sqlite") as conn:
        assert conn.execute("SELECT path FROM seen ORDER BY path").fetchall() == [
            ("a.py",),
            ("b.py",),
        ]


def test_null_output_preserves_unusual_paths(git_repo: GitRepo) -> None:
    """NUL-separated output keeps a filename containing a newline intact."""
    unusual = "docs/name\nwith-newline.py"
    git_repo.commit_file(unusual, "text\n", "unusual")

    result = sample(git_repo, "--null", "--count=10")

    assert result.returncode == 0, result.stderr
    assert result.stdout == unusual + "\0"


def test_seen_state_is_a_sqlite_database(git_repo: GitRepo) -> None:
    """Sampled file state lives in SQLite rather than JSON."""
    git_repo.commit_file("a.py", "x = 1\n", "a")

    assert sampled_paths(git_repo, "--count=1") == ["a.py"]

    path = git_repo.git_dir() / "git-sample-files" / "state.sqlite"
    assert path.read_bytes().startswith(b"SQLite format 3\0")
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT path FROM seen").fetchall() == [("a.py",)]


def test_samples_unseen_files_until_exhausted(git_repo: GitRepo) -> None:
    """Each run returns new random files and records them in git state."""
    allowed = [f"src/file_{n:02}.py" for n in range(15)]
    for path in allowed:
        git_repo.commit_file(path, "value = 1\n", path)
    git_repo.commit_file("assets/logo.svg", "<svg/>\n", "svg")

    first = sampled_paths(git_repo, "--count=10")
    assert len(first) == 10
    assert len(set(first)) == 10
    assert set(first) <= set(allowed)

    second = sampled_paths(git_repo, "--count=10")
    assert len(second) == 5
    assert set(second) == set(allowed) - set(first)
    assert set(second).isdisjoint(first)

    third = sample(git_repo, "--count=10")
    assert third.returncode == 0
    assert third.stdout == ""
    assert "no unsampled" in third.stderr.lower()
    assert git_repo.output("status", "--porcelain") == ""


def test_concurrent_sampling_reserves_each_path_once(git_repo: GitRepo) -> None:
    """Concurrent samplers neither duplicate nor lose recorded paths."""
    allowed = [f"src/file_{n:02}.py" for n in range(24)]
    for path in allowed:
        git_repo.commit_file(path, "value = 1\n", path)

    processes = [
        subprocess.Popen(
            [sys.executable, str(SCRIPT), "--count=4"],
            cwd=git_repo.path,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        for _ in range(6)
    ]
    results = [
        (*process.communicate(timeout=30), process.returncode)
        for process in processes
    ]

    assert all(returncode == 0 for _stdout, _stderr, returncode in results), results
    sampled = [path for stdout, _stderr, _returncode in results for path in stdout.splitlines()]
    assert len(sampled) == len(set(sampled)) == len(allowed)
    assert set(sampled) == set(allowed)
    with sqlite3.connect(git_repo.git_dir() / "git-sample-files" / "state.sqlite") as conn:
        assert {row[0] for row in conn.execute("SELECT path FROM seen")} == set(allowed)


def test_filters_file_types(git_repo: GitRepo) -> None:
    """Media, graphics, binary, lock, and minified files are skipped."""
    cases = [
        ("src/app.py", b"print('hi')\n", True),
        ("docs/guide.md", b"# guide\n", True),
        ("bin/tool", b"#!/bin/sh\necho hi\n", True),
        ("assets/logo.svg", b"<svg/>\n", False),
        ("assets/photo.png", b"\x89PNG\r\n\x1a\n" + b"\0" * 16, False),
        ("assets/font.woff2", b"wOF2" + b"\0" * 16, False),
        ("assets/paper.pdf", b"%PDF-1.7\n", False),
        ("data/blob.dat", b"abc\0def", False),
        ("package-lock.json", b"{}\n", False),
        ("poetry.lock", b"[[package]]\n", False),
        ("static/app.min.js", b"var a=1;\n", False),
        ("static/app.js.map", b"{}\n", False),
    ]
    for path, content, _included in cases:
        git_repo.commit_file(path, content, path)

    paths = sampled_paths(git_repo, "--count=100")
    expected = {path for path, _content, included in cases if included}
    assert set(paths) == expected


def test_skips_symlinks_and_missing_worktree_files(git_repo: GitRepo) -> None:
    """Only existing tracked regular files are sampled."""
    git_repo.commit_file("real.py", "x = 1\n", "real")
    git_repo.commit_file("gone.py", "x = 2\n", "gone")
    git_repo.file("gone.py").unlink()
    link = git_repo.file("link.py")
    link.symlink_to("real.py")
    git_repo.run_git("add", "--", "link.py")
    git_repo.run_git("commit", "-m", "link")

    assert sampled_paths(git_repo, "--count=10") == ["real.py"]


def test_extra_exclude_patterns(git_repo: GitRepo) -> None:
    """--exclude removes additional glob matches."""
    for path in ("src/app.py", "docs/guide.md", "notes.txt", "assets/logo.svg"):
        git_repo.commit_file(path, "text\n", path)

    paths = sampled_paths(
        git_repo,
        "--count=10",
        "--exclude",
        "*.md",
        "--exclude=*.txt",
    )
    assert paths == ["src/app.py"]


def test_dry_run_does_not_record(git_repo: GitRepo) -> None:
    """--dry-run prints a sample without changing the seen state."""
    for path in ("a.py", "b.py"):
        git_repo.commit_file(path, "x = 1\n", path)

    dry = sampled_paths(git_repo, "--dry-run", "--count=1")
    assert len(dry) == 1
    assert set(sampled_paths(git_repo, "--count=10")) == {"a.py", "b.py"}
    assert sampled_paths(git_repo, "--count=10") == []


def test_stats_reports_sampled_and_unsampled_counts_without_sampling(git_repo: GitRepo) -> None:
    """--stats reports current counts and leaves files available for sampling."""
    for path in ("a.py", "b.py", "c.py"):
        git_repo.commit_file(path, "x = 1\n", path)

    first = sampled_paths(git_repo, "--count=1")

    stats = sample(git_repo, "--stats")
    assert stats.returncode == 0
    expected_stats = "status      count\n----------  -----\neligible        3\nsampled         1\nunsampled       2\n"
    assert stats.stdout == expected_stats
    assert stats.stderr == ""

    status = sample(git_repo, "--status")
    assert status.returncode == 0
    assert status.stdout == expected_stats
    remaining = set(sampled_paths(git_repo, "--count=10"))
    assert remaining == {"a.py", "b.py", "c.py"} - set(first)


def test_lists_eligible_sampled_and_unsampled_files_read_only(git_repo: GitRepo) -> None:
    """Listing modes print all matching files without changing sampling state."""
    for path in ("a.py", "b.py", "c.py"):
        git_repo.commit_file(path, "x = 1\n", path)
    git_repo.commit_file("assets/logo.svg", "<svg/>\n", "svg")

    sampled = sampled_paths(git_repo, "--count=1")
    state = git_repo.git_dir() / "git-sample-files" / "state.sqlite"
    state_before = state.read_bytes()

    assert sampled_paths(git_repo, "--eligible") == ["a.py", "b.py", "c.py"]
    assert sampled_paths(git_repo, "--sampled") == sorted(sampled)
    assert sampled_paths(git_repo, "--unsampled") == sorted({"a.py", "b.py", "c.py"} - set(sampled))
    assert state.read_bytes() == state_before


def test_reset_forgets_history(git_repo: GitRepo) -> None:
    """--reset clears the recorded files so they can be sampled again."""
    for path in ("a.py", "b.py", "c.py"):
        git_repo.commit_file(path, "x = 1\n", path)

    first = sampled_paths(git_repo, "--count=1")
    assert len(first) == 1
    reset = sample(git_repo, "--reset")
    assert reset.returncode == 0
    assert reset.stdout == ""
    assert set(sampled_paths(git_repo, "--count=10")) == {"a.py", "b.py", "c.py"}


def test_no_eligible_files(git_repo: GitRepo) -> None:
    """A repository with only excluded files succeeds with a message."""
    git_repo.commit_file("assets/logo.svg", "<svg/>\n", "svg")

    result = sample(git_repo, "--count=10")
    assert result.returncode == 0
    assert result.stdout == ""
    assert "no eligible" in result.stderr.lower()


def test_config_file_controls_ignored_patterns(git_repo: GitRepo) -> None:
    """The shared config file supplies ignore globs in place of built-ins."""
    git_repo.commit_file("src/app.py", "x = 1\n", "app")
    git_repo.commit_file("docs/guide.md", "# guide\n", "guide")
    git_repo.commit_file("assets/logo.svg", "<svg/>\n", "svg")
    git_repo.commit_file("data/blob.dat", b"abc\0def", "blob")
    write_ignore_config("# comment\n\n*.md\n")

    paths = sampled_paths(git_repo, "--count=100")
    assert set(paths) == {"src/app.py", "assets/logo.svg"}


def test_config_file_negations_reinclude_matching_paths(git_repo: GitRepo) -> None:
    """Negated globs re-include files matched by earlier ignore patterns."""
    for path in (
        "src/app.py",
        "README.md",
        "docs/guide.md",
        "plans/roadmap.md",
        "docs/plans/spec.md",
        "docs/myplans/notes.md",
    ):
        git_repo.commit_file(path, "text\n", path)
    write_ignore_config("*.md\n!plans/*\n!*/plans/*\n")

    paths = sampled_paths(git_repo, "--count=100")
    assert set(paths) == {
        "src/app.py",
        "plans/roadmap.md",
        "docs/plans/spec.md",
    }


def test_env_var_selects_ignore_config(git_repo: GitRepo, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """GIT_REVIEW_IGNORE overrides the default config file path."""
    git_repo.commit_file("src/app.py", "x = 1\n", "app")
    git_repo.commit_file("docs/guide.md", "# guide\n", "guide")
    write_ignore_config("*.py\n")
    custom = tmp_path / "custom-ignore"
    custom.write_text("*.md\n", encoding="utf-8")
    monkeypatch.setenv("GIT_REVIEW_IGNORE", str(custom))

    assert sampled_paths(git_repo, "--count=10") == ["src/app.py"]


def test_samples_from_subdirectory_across_repo(git_repo: GitRepo) -> None:
    """Running from a subdirectory samples files rooted at the worktree."""
    git_repo.commit_file("root.py", "x = 1\n", "root")
    git_repo.commit_file("src/nested.py", "x = 2\n", "nested")

    assert set(sampled_paths(git_repo, "--count=10", cwd=git_repo.file("src"))) == {
        "root.py",
        "src/nested.py",
    }


@pytest.mark.parametrize(
    "args",
    [
        ("--count=0",),
        ("--count=-1",),
        ("--count=abc",),
    ],
)
def test_invalid_count_fails(git_repo: GitRepo, args: tuple[str, ...]) -> None:
    """Reject non-positive or non-numeric counts."""
    git_repo.commit_file("a.py", "x = 1\n", "a")

    result = sample(git_repo, *args)
    assert result.returncode == 2
    assert result.stdout == ""


def test_outside_repository_fails(tmp_path: Path) -> None:
    """Report an error outside a git worktree."""
    outside = tmp_path / "outside"
    outside.mkdir()

    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=outside,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 2
    assert "not inside a git repository" in result.stderr.lower()
