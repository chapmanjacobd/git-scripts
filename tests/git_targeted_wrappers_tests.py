#!/usr/bin/env pytest
"""Focused tests for the safety and failure handling of small wrappers."""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from pathlib import Path

from conftest import GitRepo


def run(
    repo: GitRepo,
    run_script,
    script: str,
    *args: str,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run one of the targeted scripts in *repo*."""
    return run_script(
        script,
        *args,
        cwd=repo.path,
        env=env if env is not None else repo.env,
    )


def fake_command(
    directory: Path,
    name: str,
    body: str,
) -> Path:
    """Create an executable fake command and return its path."""
    command = directory / name
    command.write_text(f"#!/bin/sh\n{body}\n")
    command.chmod(0o755)
    return command


def pushf_environment(tmp_path: Path, status: int = 0) -> tuple[dict[str, str], Path]:
    """Return an environment and argument log for a fake git executable."""
    bindir = tmp_path / "bin"
    bindir.mkdir(parents=True)
    arguments = tmp_path / "push-args"
    fake_command(
        bindir,
        "git",
        'printf "%s\\n" "$@" > "$GIT_PUSHF_ARGS"\nexit "$FAKE_GIT_STATUS"',
    )
    env = os.environ.copy()
    env["PATH"] = f"{bindir}{os.pathsep}{env['PATH']}"
    env["GIT_PUSHF_ARGS"] = str(arguments)
    env["FAKE_GIT_STATUS"] = str(status)
    return env, arguments


def test_pushf_rejects_options_that_weaken_safety(tmp_path: Path, run_script) -> None:
    """Unsafe force options are rejected before git is invoked."""
    unsafe_options = (
        "-f",
        "-vf",
        "--force",
        "--force=true",
        "--no-force",
        "--no-force-with-lease",
        "--no-force-with-lease=main",
        "--no-force-if-includes",
        "--no-force-if-includes=true",
    )
    for option in unsafe_options:
        env, arguments = pushf_environment(tmp_path / option.replace("/", "_"))
        result = run_script(
            "git-pushf",
            option,
            cwd=tmp_path,
            env=env,
        )

        assert result.returncode == 2, (option, result.stderr)
        assert "refusing unsafe option" in result.stderr
        assert not arguments.exists()


def test_pushf_preserves_custom_force_with_lease_and_git_status(
    tmp_path: Path, run_script
) -> None:
    """A custom lease remains safe, and git's exit status is returned."""
    env, arguments = pushf_environment(tmp_path, status=23)
    result = run_script(
        "git-pushf",
        "--force-with-lease=main:expected",
        "origin",
        "main",
        cwd=tmp_path,
        env=env,
    )

    assert result.returncode == 23
    assert arguments.read_text().splitlines() == [
        "push",
        "--force-with-lease=main:expected",
        "--force-if-includes",
        "origin",
        "main",
    ]


def test_ls_supports_status_equals_and_preserves_dash_pathspec(
    git_repo: GitRepo, run_script
) -> None:
    """The equals form filters one status while retaining ``--`` pathspecs."""
    git_repo.commit_file("-dash.txt", "content\n", "dash path")

    result = run(git_repo, run_script, "git-ls", "--status=H", "--", "-dash.txt")

    assert result.returncode == 0, result.stderr
    assert result.stdout == "-dash.txt\n"


def test_ls_rejects_status_values_that_are_not_single_characters(
    git_repo: GitRepo, run_script
) -> None:
    """Status filters must contain exactly one status character."""
    for option in ("--status=", "--status=HM"):
        result = run(git_repo, run_script, "git-ls", option)

        assert result.returncode == 2
        assert result.stdout == ""
        assert "single status letter" in result.stderr


def test_ls_combines_ignored_and_status_filters(
    git_repo: GitRepo, run_script
) -> None:
    """The status filter applies to ignored files instead of being discarded."""
    git_repo.file(".gitignore").write_text("ignored.txt\n")
    git_repo.file("ignored.txt").write_text("ignored\n")

    result = run(
        git_repo,
        run_script,
        "git-ls",
        "--ignored",
        "--status=?",
        "--",
        "ignored.txt",
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout == "ignored.txt\n"


def fzf_environment(
    repo: GitRepo, bindir: Path, body: str
) -> dict[str, str]:
    """Return a repository environment containing a fake fzf."""
    bindir.mkdir()
    fake_command(bindir, "fzf", body)
    env = repo.env
    env["PATH"] = f"{bindir}{os.pathsep}{env['PATH']}"
    return env


def test_select_commit_prints_hash_from_successful_fzf(
    git_repo: GitRepo, run_script, tmp_path: Path
) -> None:
    """A selected log line still produces only its commit hash."""
    commit = git_repo.commit_file("file.txt", "content\n", "select me")
    env = fzf_environment(
        git_repo,
        tmp_path / "bin",
        'printf "%s subject\\n" "$SELECTED_HASH"',
    )
    env["SELECTED_HASH"] = commit

    result = run(git_repo, run_script, "git-select-commit", env=env)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == commit


def test_select_commit_propagates_fzf_failures(
    git_repo: GitRepo, run_script, tmp_path: Path
) -> None:
    """Cancellation and other fzf failures are returned without fake output."""
    for status in (1, 130):
        env = fzf_environment(
            git_repo,
            tmp_path / f"bin-{status}",
            f'printf "%s\\n" "deadbeef failed"\nexit {status}',
        )

        result = run(git_repo, run_script, "git-select-commit", env=env)

        assert result.returncode == status
        assert result.stdout == ""


def test_select_commit_reports_missing_fzf(
    git_repo: GitRepo, run_script, tmp_path: Path
) -> None:
    """Missing fzf has a clear diagnostic and a command-not-found status."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    git_path = shutil.which("git")
    assert git_path is not None
    fake_command(
        bindir,
        "git",
        f"exec {shlex.quote(git_path)} \"$@\"",
    )
    env = git_repo.env
    env["PATH"] = str(bindir)

    result = run(git_repo, run_script, "git-select-commit", env=env)

    assert result.returncode == 127
    assert "fzf was not found on PATH" in result.stderr
