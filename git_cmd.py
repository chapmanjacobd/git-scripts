"""Small helpers shared by the git-* wrapper commands."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path


def git_capture(
    args: Sequence[str],
    *,
    cwd: str | os.PathLike[str] | None = None,
    env: dict[str, str] | None = None,
    merge_stderr: bool = False,
) -> subprocess.CompletedProcess[str]:
    """Run git and capture decoded stdout (and optionally merged stderr)."""
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=env,
        text=True,
        encoding="utf-8",
        errors="surrogateescape",
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT if merge_stderr else subprocess.PIPE,
        check=False,
    )


def git_stdout(
    args: Sequence[str],
    *,
    cwd: str | os.PathLike[str] | None = None,
    env: dict[str, str] | None = None,
) -> str:
    """Return stdout from git without its trailing newline, or empty on error."""
    result = git_capture(args, cwd=cwd, env=env)
    if result.returncode != 0:
        return ""
    return result.stdout.rstrip("\n")


def git(
    args: Sequence[str],
    *,
    cwd: str | os.PathLike[str] | None = None,
    env: dict[str, str] | None = None,
    stdout: int | None = None,
    stderr: int | None = None,
) -> int:
    """Run git with inherited stdio and return its exit status."""
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=env,
        stdout=stdout,
        stderr=stderr,
        check=False,
    )
    return result.returncode


def sibling(name: str) -> str:
    """Return the path to a sibling command in this repository."""
    local = Path(__file__).resolve().with_name(name)
    if local.exists():
        return str(local)
    installed = shutil.which(name)
    return installed if installed is not None else str(local)


def run_sibling(
    name: str,
    args: Sequence[str] = (),
    *,
    cwd: str | os.PathLike[str] | None = None,
    env: dict[str, str] | None = None,
) -> int:
    """Run a sibling Python command with inherited stdio."""
    return subprocess.run(
        [sys.executable, sibling(name), *args],
        cwd=cwd,
        env=env,
        check=False,
    ).returncode


def capture_sibling(
    name: str,
    args: Sequence[str] = (),
    *,
    cwd: str | os.PathLike[str] | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a sibling Python command and capture its decoded output."""
    return subprocess.run(
        [sys.executable, sibling(name), *args],
        cwd=cwd,
        env=env,
        text=True,
        encoding="utf-8",
        errors="surrogateescape",
        capture_output=True,
        check=False,
    )


def read_prompt(prompt: str) -> str:
    """Read one line from stdin, showing *prompt* only on a terminal."""
    if sys.stdin.isatty():
        sys.stderr.write(prompt)
        sys.stderr.flush()
    return sys.stdin.readline().removesuffix("\n")
