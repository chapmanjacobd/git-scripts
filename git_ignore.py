"""Shared path and gitignore-file helpers for the git-ignore commands."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


class IgnoreError(Exception):
    """An invalid ignore request or failed Git operation."""


def git_out(args: list[str], cwd: str) -> str:
    """Return stripped stdout from a successful git command."""
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        text=True,
        encoding="utf-8",
        errors="surrogateescape",
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        detail = result.stderr.strip() or f"git {' '.join(args)} failed"
        raise IgnoreError(detail)
    return result.stdout.rstrip("\n")


def escape_literal(path: str) -> str:
    """Return a gitignore pattern matching only *path*."""
    trailing_spaces = len(path) - len(path.rstrip(" "))
    escaped = []
    for index, char in enumerate(path):
        if char == "\\" or char in "*?[]" or (index == 0 and char in "#!"):
            escaped.append("\\" + char)
        elif char == " " and index >= trailing_spaces:
            escaped.append("\\ ")
        else:
            escaped.append(char)
    return "".join(escaped)


def normalize(root: Path, cwd: str, argument: str) -> str:
    """Convert an argument to a repository-relative path or pattern."""
    if not argument:
        raise IgnoreError("empty path")
    if "\n" in argument or "\r" in argument:
        raise IgnoreError("paths containing newlines cannot be added to ignore")
    root_text = os.path.normpath(str(root))
    if os.path.isabs(argument):
        if argument == root_text or argument.startswith(root_text + os.sep):
            candidate = argument
        elif not os.path.exists(argument):
            # Keep the convenience where /path means repo-root-relative.
            candidate = os.path.join(root_text, argument.lstrip("/"))
        else:
            raise IgnoreError(f"path is outside the repository: {argument}")
    else:
        candidate = os.path.join(cwd, argument)
    absolute = os.path.normpath(candidate)
    try:
        common = os.path.commonpath((root_text, absolute))
    except ValueError as exc:
        raise IgnoreError(f"path is outside the repository: {argument}") from exc
    if common != root_text:
        raise IgnoreError(f"path is outside the repository: {argument}")
    relative = os.path.relpath(absolute, root_text)
    if relative in (".", ""):
        raise IgnoreError(f"not a path inside the repository: {argument}")
    relative = relative.replace(os.sep, "/")
    if argument.endswith("/") and not relative.endswith("/"):
        relative += "/"
    return relative


def untrack_and_ignore(
    root: Path,
    paths: list[str],
    target: Path,
    patterns: list[str],
    prog: str,
) -> None:
    """Untrack *paths*, commit the removal, optionally pull, then ignore them."""

    def run(args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            ["git", *args],
            cwd=root,
            text=True,
            encoding="utf-8",
            errors="surrogateescape",
            capture_output=True,
            check=False,
        )
        if check and result.returncode != 0:
            detail = result.stderr.strip() or f"git {' '.join(args)} failed"
            raise IgnoreError(detail)
        return result

    run(["rm", "--cached", "--", *paths])
    run(["commit", "-m", "untrack"])

    sys.stderr.write(f"{prog}: pull after untracking? [y/N] ")
    sys.stderr.flush()
    response = sys.stdin.readline()
    if response[:1] in ("y", "Y"):
        before = run(["rev-parse", "--verify", "--quiet", "refs/stash"], check=False)
        stash_before = before.stdout.strip() if before.returncode == 0 else ""
        sys.stderr.write(f"{prog}: stashing working changes; find them with: git stash list\n")
        stash_result = run(
            ["stash", "push", "--include-untracked", "-m", f"{prog}: before pull"],
            check=False,
        )
        if stash_result.returncode != 0:
            detail = stash_result.stderr.strip() or "git stash push failed"
            raise IgnoreError(f"could not stash working changes; nothing was pulled: {detail}")
        after = run(["rev-parse", "--verify", "--quiet", "refs/stash"], check=False)
        stash_after = after.stdout.strip() if after.returncode == 0 else ""
        stash = stash_after if stash_after != stash_before else ""
        if stash:
            print(f"{prog}: working changes are in stash {stash}", file=sys.stderr)
        pull = run(["pull"], check=False)
        if pull.stdout:
            sys.stdout.write(pull.stdout)
        if pull.stderr:
            sys.stderr.write(pull.stderr)
        pull_failure = ""
        if pull.returncode != 0:
            detail = pull.stderr.strip() or pull.stdout.strip() or "git pull failed"
            pull_failure = f"pull failed: {detail}"
        if stash:
            pop = run(["stash", "pop"], check=False)
            restore_failure = ""
            if pop.returncode != 0:
                detail = pop.stderr.strip() or pop.stdout.strip() or "git stash pop failed"
                restore_failure = (
                    f"could not restore stash {stash}; it is still in 'git stash list': "
                    f"{detail}"
                )
        else:
            restore_failure = ""
        if pull_failure or restore_failure:
            appended = append_patterns(target, patterns)
            pattern_status = (
                "ignore patterns were appended"
                if appended
                else "ignore patterns were already present"
            )
            failures = "; ".join(
                failure for failure in (pull_failure, restore_failure) if failure
            )
            raise IgnoreError(f"{failures}; {pattern_status}")
    append_patterns(target, patterns)


def append_patterns(target: Path, patterns: list[str]) -> bool:
    """Append patterns that are not already present, preserving the rest."""
    existing_text = ""
    existing: set[str] = set()
    if target.exists():
        with open(
            target,
            "r",
            encoding="utf-8",
            errors="surrogateescape",
            newline="",
        ) as handle:
            existing_text = handle.read()
        existing = set(existing_text.splitlines())
    additions = []
    for pattern in patterns:
        if pattern in existing:
            continue
        existing.add(pattern)
        additions.append(pattern)
    if not additions:
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(
        target,
        "a",
        encoding="utf-8",
        errors="surrogateescape",
        newline="",
    ) as handle:
        if existing_text and not existing_text.endswith(("\n", "\r")):
            handle.write("\n")
        for pattern in additions:
            handle.write(pattern + "\n")
    return True
