"""Shared hunk-level history rewriting helpers.

The removal-folding engine used by ``git-squash-removals`` and ``git-review``
lives here: commit and diff parsing, blame-based ownership, temporary-index
rewriting, and verification that the final tree is unchanged.
"""

from __future__ import annotations

import difflib
import os
import re
import shlex
import subprocess
import tempfile
import time
from collections import defaultdict
from collections.abc import Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field

SHORT_SHA_LEN = 7
LINE_MARGIN = 4
HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
IDENTITY_RE = re.compile(r"^(.*) <([^>]*)> (-?\d+ [+-]\d{4})$")
BLAME_RE = re.compile(r"^([0-9a-f]{40}) (\d+) (\d+)(?: \d+)?$")
OPERATION_MARKERS = (
    "MERGE_HEAD",
    "CHERRY_PICK_HEAD",
    "REVERT_HEAD",
    "rebase-merge",
    "rebase-apply",
    "sequencer",
)
REPO_ROOT: str | None = None


class SquashError(RuntimeError):
    """Raised when a safe rewrite cannot be completed."""


@dataclass(frozen=True)
class Commit:
    """The parts of a commit needed for reporting and rewriting."""

    sha: str
    tree: str
    parent: str | None
    author_name: str
    author_email: str
    author_date: str
    committer_name: str
    committer_email: str
    committer_date: str
    message: str
    signed: bool

    @property
    def short(self) -> str:
        """Return the abbreviated commit SHA."""
        return self.sha[:SHORT_SHA_LEN]

    @property
    def subject(self) -> str:
        """Return the first line of the commit message."""
        return self.message.splitlines()[0] if self.message else ""


@dataclass
class DiffHunk:
    """One hunk from a commit diff."""

    header: str
    body: str
    old_start: int
    old_len: int
    new_start: int
    new_len: int
    deleted_lines: list[int] = field(default_factory=list)
    changed_old_lines: list[int] = field(default_factory=list)
    has_additions: bool = False
    folded: bool = False
    selected: bool = False

    @property
    def text(self) -> str:
        """Return the hunk as a patch fragment."""
        return self.header + self.body

    @property
    def old_end(self) -> int:
        """Return the last changed old-side line for overlap comparisons."""
        if self.changed_old_lines:
            return max(self.changed_old_lines)
        return self.old_start + max(self.old_len - 1, 0)

    @property
    def change_old_range(self) -> tuple[int, int]:
        """Return the old-side line range covered by this hunk's edits."""
        if self.changed_old_lines:
            return min(self.changed_old_lines), max(self.changed_old_lines)
        return self.old_start, self.old_start + max(self.old_len - 1, 0)

    def line_runs(self, prefix: str) -> list[tuple[str, ...]]:
        """Return runs of changed lines (without the prefix) from the body."""
        runs: list[tuple[str, ...]] = []
        current: list[str] = []
        for line in self.body.splitlines(keepends=True):
            if line.startswith(prefix):
                current.append(line[1:])
            elif line.startswith("\\"):
                continue
            else:
                if current:
                    runs.append(tuple(current))
                    current = []
        if current:
            runs.append(tuple(current))
        return runs

    @property
    def is_pure_removal(self) -> bool:
        """Return whether this hunk only deletes lines."""
        return bool(self.deleted_lines) and not self.has_additions

    @property
    def display_header(self) -> str:
        """Return the hunk header without its trailing newline."""
        return self.header.rstrip("\n")


@dataclass
class FileDiff:
    """One file patch from a commit diff."""

    path: str
    header: str
    raw: str
    hunks: list[DiffHunk]
    restricted: bool
    new_file: bool
    deleted_file: bool
    binary: bool
    folded: bool = False

    @property
    def old_blob(self) -> str:
        """Return the old blob SHA from the file header, if present."""
        return self._blob(0)

    @property
    def new_blob(self) -> str:
        """Return the new blob SHA from the file header, if present."""
        return self._blob(1)

    def _blob(self, index: int) -> str:
        for line in self.header.splitlines():
            if line.startswith("index "):
                value = line.split()[1]
                parts = value.split("..")
                if len(parts) == 2 and index < 2:
                    return parts[index]
        return ""


@dataclass
class CommitDiff:
    """A commit and its parsed file patches."""

    commit: Commit
    files: list[FileDiff]


@dataclass
class Fold:
    """A removal folded into an earlier commit."""

    kind: str
    source: Commit
    owner: Commit
    path: str
    file_diff: FileDiff | None = None
    hunk: DiffHunk | None = None
    owner_lines: list[int] = field(default_factory=list)
    rewritten: list[Commit] = field(default_factory=list)

    @property
    def deleted_count(self) -> int:
        """Return the number of deleted lines covered by this fold."""
        if self.hunk is not None:
            return len(self.hunk.deleted_lines)
        if self.file_diff is not None:
            return sum(len(hunk.deleted_lines) for hunk in self.file_diff.hunks)
        return 0


@dataclass
class Skip:
    """A removal hunk that cannot be folded automatically."""

    source: Commit
    path: str
    header: str
    reason: str
    deleted_count: int = 0


@dataclass
class ProblematicDiff:
    """A full diff that touches an addition or move and needs review."""

    commit: Commit
    path: str
    reasons: tuple[str, ...]
    raw: str


@dataclass
class Plan:
    """The complete analysis and rewrite plan."""

    base: Commit
    head: Commit
    commits: list[Commit]
    diffs: dict[str, CommitDiff]
    folds: list[Fold]
    skipped: list[Skip]
    folds_by_owner: dict[str, list[Fold]]
    problematic: list[ProblematicDiff] = field(default_factory=list)


@dataclass
class RewriteOutcome:
    """What happened to one commit after replaying the range."""

    commit: Commit
    new_sha: str | None


@dataclass
class RewriteResult:
    """The rewritten history built in the object database."""

    new_head: str
    tree: str
    outcomes: list[RewriteOutcome]


def git(
    args: Sequence[str],
    *,
    input_text: str | None = None,
    env: dict[str, str] | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    """Run a git command in the repository and capture its output."""
    command = ["git", *args]
    result = subprocess.run(
        command,
        cwd=REPO_ROOT,
        input=input_text,
        text=True,
        encoding="utf-8",
        errors="surrogateescape",
        capture_output=True,
        env=env,
        check=False,
    )
    if check and result.returncode != 0:
        detail = (result.stderr or "").strip() or f"{shlex.join(command)} failed"
        raise SquashError(detail)
    return result


def resolve(revision: str) -> str:
    """Resolve *revision* to a full commit SHA."""
    result = git(
        ["rev-parse", "--verify", "--end-of-options", f"{revision}^{{commit}}"],
        check=False,
    )
    if result.returncode != 0:
        raise SquashError(f"not a commit: {revision}")
    return result.stdout.strip()


def tree_of(revision: str) -> str:
    """Return the tree SHA recorded by *revision*."""
    return git(["rev-parse", f"{revision}^{{tree}}"]).stdout.strip()


def parse_identity(line: str, role: str) -> tuple[str, str, str]:
    """Split an author or committer line into name, email, and date."""
    match = IDENTITY_RE.match(line)
    if match is None:
        raise SquashError(f"cannot parse {role} line: {line!r}")
    return match.group(1), match.group(2), match.group(3)


def read_commit(revision: str) -> Commit:
    """Read the metadata and single parent of *revision*."""
    sha = resolve(revision)
    raw = git(["cat-file", "commit", sha]).stdout
    header, separator, message = raw.partition("\n\n")
    if not separator:
        raise SquashError(f"commit {sha[:SHORT_SHA_LEN]} has no message separator")

    tree = ""
    parents: list[str] = []
    author_line = ""
    committer_line = ""
    signed = False
    for line in header.splitlines():
        if line.startswith("tree "):
            tree = line[5:]
        elif line.startswith("parent "):
            parents.append(line[7:])
        elif line.startswith("author "):
            author_line = line[7:]
        elif line.startswith("committer "):
            committer_line = line[10:]
        elif line.startswith("gpgsig"):
            signed = True
    if not tree or not author_line or not committer_line:
        raise SquashError("commit object is missing its tree, author, or committer")
    if len(parents) > 1:
        raise SquashError(f"merge commit is not supported: {sha[:SHORT_SHA_LEN]}")

    author_name, author_email, author_date = parse_identity(author_line, "author")
    committer_name, committer_email, committer_date = parse_identity(committer_line, "committer")
    return Commit(
        sha=sha,
        tree=tree,
        parent=parents[0] if parents else None,
        author_name=author_name,
        author_email=author_email,
        author_date=author_date,
        committer_name=committer_name,
        committer_email=committer_email,
        committer_date=committer_date,
        message=message,
        signed=signed,
    )


def default_base() -> str:
    """Return the upstream commit when no base was given."""
    result = git(
        ["rev-parse", "--verify", "--end-of-options", "@{upstream}^{commit}"],
        check=False,
    )
    if result.returncode != 0:
        raise SquashError("no BASE given and the current branch has no upstream")
    return result.stdout.strip()


def set_root(root: str) -> None:
    """Set the repository root used by subsequent module helpers."""
    global REPO_ROOT
    REPO_ROOT = root


def parse_diff_path(line: str) -> str:
    """Return the path from a ---/+++ diff header."""
    value = line.rstrip("\n")
    if "\t" in value:
        value = value.split("\t", 1)[0]
    if value in ("/dev/null", "a/", "b/"):
        return value
    if value.startswith(("a/", "b/")):
        return value[2:]
    return value


def parse_diff_hunks(text: str) -> list[FileDiff]:
    """Split a full Git diff into per-file patches and hunks."""
    lines = text.splitlines(keepends=True)
    starts = [index for index, line in enumerate(lines) if line.startswith("diff --git ")]
    starts.append(len(lines))
    files: list[FileDiff] = []
    for position in range(len(starts) - 1):
        block = lines[starts[position] : starts[position + 1]]
        raw = "".join(block)
        old_path = None
        new_path = None
        hunk_starts: list[int] = []
        for index, line in enumerate(block):
            if line.startswith("--- "):
                old_path = parse_diff_path(line[4:])
            elif line.startswith("+++ "):
                new_path = parse_diff_path(line[4:])
            elif line.startswith("@@ "):
                hunk_starts.append(index)
        path = new_path if new_path not in (None, "/dev/null") else old_path
        if not path or path in ("a/", "b/"):
            continue
        binary = any("Binary files " in line or "GIT binary patch" in line for line in block)
        new_file = any(line.startswith("new file mode ") for line in block)
        deleted_file = any(line.startswith("deleted file mode ") for line in block)
        if not hunk_starts:
            files.append(FileDiff(path, raw, raw, [], True, new_file, deleted_file, binary))
            continue
        header = "".join(block[: hunk_starts[0]])
        hunks: list[DiffHunk] = []
        for hunk_index, start in enumerate(hunk_starts):
            end = hunk_starts[hunk_index + 1] if hunk_index + 1 < len(hunk_starts) else len(block)
            hunk_block = block[start:end]
            match = HUNK_RE.match(hunk_block[0].rstrip("\n"))
            if match is None:
                continue
            body = "".join(hunk_block[1:])
            old_start = int(match.group(1))
            old_len = int(match.group(2)) if match.group(2) is not None else 1
            new_start = int(match.group(3))
            new_len = int(match.group(4)) if match.group(4) is not None else 1
            old_line = old_start
            deleted_lines: list[int] = []
            changed_old_lines: list[int] = []
            has_additions = False
            for body_line in body.splitlines(keepends=True):
                if body_line.startswith(" "):
                    old_line += 1
                elif body_line.startswith("-"):
                    deleted_lines.append(old_line)
                    changed_old_lines.append(old_line)
                    old_line += 1
                elif body_line.startswith("+"):
                    has_additions = True
                    changed_old_lines.append(max(old_line - 1, 0))
            hunks.append(
                DiffHunk(
                    header=hunk_block[0],
                    body=body,
                    old_start=old_start,
                    old_len=old_len,
                    new_start=new_start,
                    new_len=new_len,
                    deleted_lines=deleted_lines,
                    changed_old_lines=changed_old_lines,
                    has_additions=has_additions,
                )
            )
        files.append(
            FileDiff(
                path,
                header,
                raw,
                hunks,
                binary or new_file or deleted_file,
                new_file,
                deleted_file,
                binary,
            )
        )
    return files


def commit_diff(commit: Commit) -> CommitDiff:
    """Parse the diff introduced by *commit*."""
    if commit.parent is None:
        raise SquashError(f"root commit is not supported: {commit.short}")
    result = git(
        [
            "diff",
            "--unified=3",
            "--no-color",
            "--no-ext-diff",
            "--no-renames",
            "--binary",
            "--full-index",
            commit.parent,
            commit.sha,
        ]
    )
    return CommitDiff(commit, parse_diff_hunks(result.stdout))


def tree_has_path(tree: str, path: str) -> bool:
    """Return whether *tree* contains *path*."""
    result = git(["ls-tree", "-z", tree, "--", path], check=False)
    return result.returncode == 0 and bool(result.stdout.strip("\0"))


def blame_lines(revision: str, path: str, line_numbers: Sequence[int]) -> list[tuple[str, int]]:
    """Return (blame commit, original line number) for each requested line."""
    wanted = sorted(set(line_numbers))
    if not wanted:
        return []
    result_by_line: dict[int, tuple[str, int]] = {}
    runs: list[tuple[int, int]] = []
    start = previous = wanted[0]
    for number in wanted[1:]:
        if number == previous + 1:
            previous = number
            continue
        runs.append((start, previous))
        start = previous = number
    runs.append((start, previous))

    for run_start, run_end in runs:
        result = git(
            [
                "blame",
                "--line-porcelain",
                "-L",
                f"{run_start},{run_end}",
                revision,
                "--",
                path,
            ]
        )
        for line in result.stdout.splitlines():
            match = BLAME_RE.match(line)
            if match is not None:
                result_by_line[int(match.group(3))] = (
                    match.group(1),
                    int(match.group(2)),
                )
    missing = [number for number in wanted if number not in result_by_line]
    if missing:
        raise SquashError(f"cannot blame {path} lines {missing} at {revision[:SHORT_SHA_LEN]}")
    return [result_by_line[number] for number in wanted]


def analysis_commits(base: Commit, head: Commit) -> list[Commit]:
    """Return the linear commits in base..head, oldest first."""
    ancestor = git(["merge-base", "--is-ancestor", base.sha, head.sha], check=False)
    if ancestor.returncode != 0:
        raise SquashError(f"{base.short} is not an ancestor of {head.short}")
    linear = git(["rev-list", "--reverse", "--first-parent", f"{base.sha}..{head.sha}"]).stdout.split()
    all_commits = git(["rev-list", "--reverse", f"{base.sha}..{head.sha}"]).stdout.split()
    if linear != all_commits:
        raise SquashError("cannot rewrite across merge commits")
    commits: list[Commit] = []
    for sha in linear:
        commit = read_commit(sha)
        if commit.parent is None:
            raise SquashError(f"root commit is not supported: {commit.short}")
        commits.append(commit)
    return commits


def build_plan(base_revision: str, *, target_owner: str | None = None) -> Plan:
    """Analyze the range and choose removal hunks to fold.

    When *target_owner* is given, only removals owned by that commit are
    selected. git-review uses this to fold later removals into its displayed
    commit without rewriting earlier commits in the range.
    """
    base = read_commit(base_revision)
    head = read_commit("HEAD")
    commits = analysis_commits(base, head)
    if not commits:
        return Plan(base, head, commits, {}, [], [], {})

    diffs = {commit.sha: commit_diff(commit) for commit in commits}
    index_by_sha = {commit.sha: index for index, commit in enumerate(commits)}
    folds: list[Fold] = []
    skipped: list[Skip] = []

    # First fold whole-file deletions. A file created and later deleted inside
    # the range can disappear from every commit that touched it before deletion.
    path_history: dict[str, list[tuple[Commit, FileDiff]]] = defaultdict(list)
    for commit in commits:
        current = diffs[commit.sha]
        for file_diff in current.files:
            if file_diff.deleted_file and not file_diff.binary:
                path = file_diff.path
                history = path_history[path]
                start_index = None
                for history_index in range(len(history) - 1, -1, -1):
                    candidate_diff = history[history_index][1]
                    if candidate_diff.deleted_file:
                        break
                    if candidate_diff.new_file:
                        start_index = history_index
                        break
                if start_index is not None:
                    segment = history[start_index:]
                    if (
                        all(not fd.folded for _candidate, fd in segment)
                        and (target_owner is None or segment[0][0].sha == target_owner)
                    ):
                        for _candidate, fd in segment:
                            fd.folded = True
                        file_diff.folded = True
                        folds.append(
                            Fold(
                                "file",
                                commit,
                                segment[0][0],
                                path,
                                file_diff=file_diff,
                                rewritten=[candidate for candidate, _fd in segment],
                            )
                        )
                        continue
                if target_owner is not None:
                    continue
                deleted_count = sum(
                    len(hunk.deleted_lines) for hunk in file_diff.hunks
                )
                if tree_has_path(base.tree, path):
                    skipped.append(
                        Skip(
                            commit,
                            path,
                            "deleted file",
                            "file existed before the base commit",
                            deleted_count,
                        )
                    )
                else:
                    skipped.append(
                        Skip(
                            commit,
                            path,
                            "deleted file",
                            "file was not created inside the commit range",
                            deleted_count,
                        )
                    )
        for file_diff in current.files:
            path_history[file_diff.path].append((commit, file_diff))

    # Then fold deletion-only hunks whose deleted lines all blame to one
    # earlier commit in the range.
    for commit in commits:
        current = diffs[commit.sha]
        for file_diff in current.files:
            if file_diff.folded or file_diff.restricted:
                continue
            for hunk in file_diff.hunks:
                if hunk.folded or not hunk.is_pure_removal:
                    continue
                blamed = blame_lines(commit.parent or "", file_diff.path, hunk.deleted_lines)
                unique = list(dict.fromkeys(sha for sha, _orig in blamed))
                if len(unique) != 1:
                    skipped.append(
                        Skip(
                            commit,
                            file_diff.path,
                            hunk.display_header,
                            f"deleted lines were introduced by {len(unique)} different commits",
                            len(hunk.deleted_lines),
                        )
                    )
                    continue
                owner = commits[index_by_sha[unique[0]]] if unique[0] in index_by_sha else None
                if owner is None or index_by_sha[owner.sha] >= index_by_sha[commit.sha]:
                    if target_owner is None:
                        skipped.append(
                            Skip(
                                commit,
                                file_diff.path,
                                hunk.display_header,
                                "deleted lines were introduced before the base commit",
                                len(hunk.deleted_lines),
                            )
                        )
                    continue
                if target_owner is not None and owner.sha != target_owner:
                    continue
                hunk.folded = True
                folds.append(
                    Fold(
                        "hunk",
                        commit,
                        owner,
                        file_diff.path,
                        file_diff=file_diff,
                        hunk=hunk,
                        owner_lines=sorted({orig for _sha, orig in blamed}),
                    )
                )

    folds_by_owner: dict[str, list[Fold]] = defaultdict(list)
    for fold in folds:
        if fold.kind == "hunk":
            folds_by_owner[fold.owner.sha].append(fold)
    folded_keys = {
        (fold.source.sha, fold.path, fold.hunk.header.strip())
        for fold in folds
        if fold.hunk is not None
    }
    problematic = find_problematic_diffs(commits, diffs, folded_keys)
    return Plan(base, head, commits, diffs, folds, skipped, folds_by_owner, problematic)


def find_problematic_diffs(
    commits: Sequence[Commit],
    diffs: dict[str, CommitDiff],
    folded_keys: set[tuple[str, str, str]],
) -> list[ProblematicDiff]:
    """Find diffs where a folded removal hunk touches additions or moves."""
    problematic: list[ProblematicDiff] = []
    for commit in commits:
        for file_diff in diffs[commit.sha].files:
            if file_diff.restricted:
                continue
            hunks = file_diff.hunks
            selected: set[int] = set()
            reasons: set[str] = set()
            for index, hunk in enumerate(hunks):
                key = (commit.sha, file_diff.path, hunk.header.strip())
                if key not in folded_keys or not hunk.is_pure_removal:
                    continue
                deleted_runs = {run for run in hunk.line_runs("-") if run}
                move_indices: set[int] = set()
                touch_indices: set[int] = set()
                for other_index, other in enumerate(hunks):
                    if other_index == index or not other.has_additions:
                        continue
                    other_added = {run for run in other.line_runs("+") if run}
                    if deleted_runs & other_added:
                        move_indices.add(other_index)
                    elif ranges_overlap(
                        [hunk.change_old_range],
                        [other.change_old_range],
                    ):
                        touch_indices.add(other_index)
                if move_indices:
                    reasons.add("deletion touches move")
                    selected.add(index)
                    selected.update(move_indices)
                elif touch_indices:
                    reasons.add("deletion touches addition")
                    selected.add(index)
                    selected.update(touch_indices)
            if reasons:
                selected_hunks = [hunks[index] for index in sorted(selected)]
                raw = file_diff.header + "".join(hunk.text for hunk in selected_hunks)
                problematic.append(
                    ProblematicDiff(
                        commit,
                        file_diff.path,
                        tuple(sorted(reasons)),
                        raw,
                    )
                )
    return problematic


def plan_owner_removals(target_sha: str) -> Plan:
    """Plan removal folds owned by *target_sha* within its parent..HEAD range."""
    target = read_commit(target_sha)
    if target.parent is None:
        raise SquashError("cannot fold removals into a root commit")
    return build_plan(target.parent, target_owner=target.sha)


def summary_counts(
    commits: set[str],
    files: set[str],
    hunks: int,
    lines: int,
) -> str:
    """Format a unique total count summary for a section."""
    return (
        f"{len(commits)} commit(s), {len(files)} file(s), "
        f"{hunks} hunk(s), {lines} line(s)"
    )


def commit_cell(commits: set[str]) -> str:
    """Show the short hash for a lone commit, otherwise the commit count."""
    if len(commits) == 1:
        return next(iter(commits))[:SHORT_SHA_LEN]
    return str(len(commits))


def format_count_table(
    rows: Sequence[tuple[set[str], int, int, str]],
    total: tuple[set[str], int, int, str],
    *,
    indent: str = "  ",
) -> list[str]:
    """Format a per-file count table with a total row."""
    headers = ("commits", "hunks", "lines", "path")
    data = [
        [commit_cell(commits), str(hunks), str(lines), path]
        for commits, hunks, lines, path in rows
    ]
    total_row = [
        commit_cell(total[0]),
        str(total[1]),
        str(total[2]),
        total[3],
    ]
    widths = [
        max(
            len(headers[column]),
            *(len(row[column]) for row in [*data, total_row]),
        )
        for column in range(len(headers))
    ]
    lines = [
        (
            f"{indent}{headers[0]:>{widths[0]}}  {headers[1]:>{widths[1]}}"
            f"  {headers[2]:>{widths[2]}}  {headers[3]}"
        )
    ]
    for row in [*data, total_row]:
        lines.append(
            f"{indent}{row[0]:>{widths[0]}}  {row[1]:>{widths[1]}}"
            f"  {row[2]:>{widths[2]}}  {row[3]}"
        )
    return lines


def selected_commit_log(plan: Plan, commit_shas: set[str]) -> list[str]:
    """Return git log lines for the selected commits in history order."""
    if not commit_shas:
        return []
    log = git(
        [
            "log",
            "--oneline",
            "--decorate",
            "--first-parent",
            "--no-color",
            f"{plan.base.sha}..{plan.head.sha}",
        ],
        check=False,
    )
    if log.returncode != 0:
        return []
    lines: list[str] = []
    for line in log.stdout.splitlines():
        token = line.split(maxsplit=1)[0] if line else ""
        if token and any(sha.startswith(token) for sha in commit_shas):
            lines.append(line)
    return lines


def print_plan(plan: Plan, *, verbose: int = 0) -> None:
    """Print the report and proposed rewrite."""
    del verbose
    lines: list[str] = []

    def add_section(section: list[str]) -> None:
        if not section:
            return
        if lines:
            lines.append("")
        lines.extend(section)

    if plan.problematic:
        section = [f"Diffs touching additions or moves ({len(plan.problematic)}):"]
        for item in plan.problematic:
            reasons = ", ".join(item.reasons)
            section.append(
                f"  {item.commit.short} {item.commit.subject}"
                f" {item.path} ({reasons})"
            )
            for line in item.raw.rstrip("\n").splitlines():
                section.append(f"    {line}")
        add_section(section)

    removal: list[str] = []
    source_commits = {fold.source.sha for fold in plan.folds}
    if not plan.folds:
        removal.append("No later removal hunks to fold.")
    else:
        files = {fold.path for fold in plan.folds}
        deleted_lines = sum(fold.deleted_count for fold in plan.folds)
        removal.append(
            "Removal hunks: "
            + summary_counts(source_commits, files, len(plan.folds), deleted_lines)
        )

    commit_lines = selected_commit_log(plan, source_commits)
    if commit_lines:
        removal.append("Commits:")
        removal.extend(f"  {line}" for line in commit_lines)
        removal.append("")

    if plan.folds:
        by_file: dict[str, list[Fold]] = defaultdict(list)
        for fold in plan.folds:
            by_file[fold.path].append(fold)
        rows = [
            (
                {fold.source.sha for fold in by_file[path]},
                len(by_file[path]),
                sum(fold.deleted_count for fold in by_file[path]),
                path,
            )
            for path in sorted(by_file)
        ]
        total = (
            {fold.source.sha for fold in plan.folds},
            len(plan.folds),
            sum(fold.deleted_count for fold in plan.folds),
            "total",
        )
        removal.append("Removal hunks by file:")
        removal.extend(format_count_table(rows, total))
    add_section(removal)

    if plan.skipped:
        skipped = plan.skipped
        skip_commits = {skip.source.sha for skip in skipped}
        skip_files = {skip.path for skip in skipped}
        skip_lines = sum(skip.deleted_count for skip in skipped)
        section = [
            "Skipped removal hunks: "
            + summary_counts(skip_commits, skip_files, len(skipped), skip_lines)
        ]
        skip_commit_lines = selected_commit_log(plan, skip_commits)
        if skip_commit_lines:
            section.append("Commits:")
            section.extend(f"  {line}" for line in skip_commit_lines)
            section.append("")
        section.append("Skipped hunks by file:")
        by_reason: dict[str, list[Skip]] = defaultdict(list)
        for skip in skipped:
            by_reason[skip.reason].append(skip)
        for reason in sorted(by_reason):
            group = by_reason[reason]
            section.append(f"  {reason}:")
            by_path: dict[str, list[Skip]] = defaultdict(list)
            for skip in group:
                by_path[skip.path].append(skip)
            rows = [
                (
                    {skip.source.sha for skip in by_path[path]},
                    len(by_path[path]),
                    sum(skip.deleted_count for skip in by_path[path]),
                    path,
                )
                for path in sorted(by_path)
            ]
            total = (
                {skip.source.sha for skip in group},
                len(group),
                sum(skip.deleted_count for skip in group),
                "total",
            )
            section.extend(format_count_table(rows, total, indent="    "))
        add_section(section)

    print("\n".join(lines))


@contextmanager
def temporary_index():
    """Yield an environment pointing Git at a disposable index file."""
    handle, name = tempfile.mkstemp(prefix="squash-removals-index-")
    os.close(handle)
    os.unlink(name)
    env = os.environ.copy()
    env["GIT_INDEX_FILE"] = name
    try:
        yield env
    finally:
        try:
            os.unlink(name)
        except FileNotFoundError:
            pass


def read_tree_into_index(tree: str, env: dict[str, str]) -> None:
    """Load *tree* into the temporary index."""
    result = git(["read-tree", tree], env=env)
    if result.returncode != 0:
        raise SquashError(result.stderr.strip() or "could not read a tree into the index")


def write_index_tree(env: dict[str, str]) -> str:
    """Write the temporary index as a tree object."""
    result = git(["write-tree"], env=env)
    if result.returncode != 0:
        raise SquashError(result.stderr.strip() or "could not write a tree")
    return result.stdout.strip()


def index_entry(path: str, env: dict[str, str]) -> tuple[str, str] | None:
    """Return the mode and blob SHA of *path* in the temporary index."""
    result = git(["ls-files", "-s", "-z", "--", path], env=env, check=False)
    if result.returncode != 0 or not result.stdout:
        return None
    entry = result.stdout.split("\0", 1)[0]
    meta, _, name = entry.partition("\t")
    if name != path:
        return None
    parts = meta.split()
    if len(parts) != 3:
        return None
    return parts[0], parts[1]


def remove_index_lines(
    owner: Commit,
    path: str,
    owner_lines: Sequence[int],
    env: dict[str, str],
) -> None:
    """Remove the given 1-based lines in *owner*'s version from the index file."""
    entry = index_entry(path, env)
    if entry is None:
        raise SquashError(f"cannot remove lines from missing file {path}")
    mode, blob = entry
    original_content = git(["show", f"{owner.sha}:{path}"]).stdout
    current_content = git(["cat-file", "blob", blob]).stdout
    original_lines = original_content.splitlines(keepends=True)
    current_lines = current_content.splitlines(keepends=True)
    matcher = difflib.SequenceMatcher(None, original_lines, current_lines, autojunk=False)
    mapping: dict[int, int] = {}
    for tag, old_start, old_end, new_start, _new_end in matcher.get_opcodes():
        if tag != "equal":
            continue
        for offset in range(old_end - old_start):
            mapping[old_start + offset] = new_start + offset
    targets: set[int] = set()
    for line_number in owner_lines:
        index = mapping.get(line_number - 1)
        if index is None:
            raise SquashError(
                f"cannot locate line {line_number} of {path} in {owner.short} after replay"
            )
        targets.add(index)
    new_content = "".join(
        line for index, line in enumerate(current_lines) if index not in targets
    )
    new_blob = git(["hash-object", "-w", "--stdin"], input_text=new_content).stdout.strip()
    git(["update-index", "--cacheinfo", f"{mode},{new_blob},{path}"], env=env)


def tree_entry(revision: str, path: str) -> tuple[str, str] | None:
    """Return the mode and blob SHA of *path* at *revision*, or None."""
    result = git(["ls-tree", revision, "--", path], check=False)
    if result.returncode != 0 or not result.stdout.strip():
        return None
    first = result.stdout.splitlines()[0]
    left, _, _ = first.partition("\t")
    parts = left.split()
    if len(parts) != 3:
        return None
    return parts[0], parts[2]


def update_index_entry(path: str, mode: str, blob: str, env: dict[str, str]) -> None:
    """Set *path* in the temporary index to *mode* and *blob*."""
    result = git(["update-index", "--add", "--cacheinfo", f"{mode},{blob},{path}"], env=env)
    if result.returncode != 0:
        raise SquashError(result.stderr.strip() or f"could not update {path} in the index")


def apply_restricted_file(commit: Commit, file_diff: FileDiff, env: dict[str, str]) -> None:
    """Apply a binary, new, deleted, or mode-only file change directly."""
    path = file_diff.path
    if file_diff.deleted_file:
        if index_entry(path, env) is not None:
            result = git(["update-index", "--force-remove", "--", path], env=env)
            if result.returncode != 0:
                raise SquashError(result.stderr.strip() or f"could not remove {path}")
        return
    entry = tree_entry(commit.sha, path)
    if entry is None:
        raise SquashError(f"{commit.short} does not contain {path}")
    mode, blob = entry
    if not file_diff.new_file and not file_diff.binary:
        current = index_entry(path, env)
        if current is not None:
            blob = current[1]
    update_index_entry(path, mode, blob, env)


def merge_text_file(commit: Commit, file_diff: FileDiff, env: dict[str, str]) -> None:
    """Apply *commit*'s text changes to the current index file.

    The current index file is an earlier version minus lines removed by folded
    removals, so its content is a subsequence of the commit's original parent
    file. Each change from original parent to original commit is mapped onto
    the current lines and applied directly without patch context conflicts.
    """
    path = file_diff.path
    current = index_entry(path, env)
    if current is None:
        raise SquashError(f"missing {path} while replaying {commit.short}")
    base_content = git(["show", f"{commit.parent}:{path}"]).stdout
    theirs_content = git(["show", f"{commit.sha}:{path}"]).stdout
    ours_content = git(["cat-file", "blob", current[1]]).stdout
    base_lines = base_content.splitlines(keepends=True)
    theirs_lines = theirs_content.splitlines(keepends=True)
    ours_lines = ours_content.splitlines(keepends=True)

    ours_matcher = difflib.SequenceMatcher(None, base_lines, ours_lines, autojunk=False)
    kept: dict[int, int] = {}
    for tag, old_start, old_end, new_start, _new_end in ours_matcher.get_opcodes():
        if tag == "equal":
            for offset in range(old_end - old_start):
                kept[old_start + offset] = new_start + offset
        elif tag == "insert":
            raise SquashError(
                f"cannot replay {commit.short}: {path} gained unexpected lines"
            )
    boundary = [0] * (len(base_lines) + 1)
    for index in range(len(base_lines)):
        boundary[index + 1] = kept[index] + 1 if index in kept else boundary[index]

    theirs_matcher = difflib.SequenceMatcher(None, base_lines, theirs_lines, autojunk=False)
    changes: list[tuple[int, int, list[str]]] = []
    for tag, base_start, base_end, new_start, new_end in theirs_matcher.get_opcodes():
        if tag == "equal":
            continue
        replacement = theirs_lines[new_start:new_end]
        missing = [index for index in range(base_start, base_end) if index not in kept]
        if missing:
            if not replacement and not any(index in kept for index in range(base_start, base_end)):
                # A folded removal hunk: the lines are already absent.
                continue
            raise SquashError(
                f"cannot replay {commit.short}: {path} edits a line removed earlier"
            )
        changes.append(
            (
                boundary[base_start],
                boundary[base_end],
                replacement,
            )
        )

    result = list(ours_lines)
    for start, end, replacement in sorted(changes, key=lambda item: item[0], reverse=True):
        result[start:end] = replacement
    new_blob = git(
        ["hash-object", "-w", "--stdin"], input_text="".join(result)
    ).stdout.strip()
    mode_entry = tree_entry(commit.sha, path)
    mode = mode_entry[0] if mode_entry is not None else current[0]
    update_index_entry(path, mode, new_blob, env)


def create_commit(
    commit: Commit,
    tree: str,
    parent: str | None,
    *,
    sign_mode: str,
) -> str:
    """Create a rewritten commit with *commit*'s metadata."""
    args = ["commit-tree", tree]
    if parent is not None:
        args.extend(["-p", parent])
    should_sign = sign_mode == "all" or (sign_mode == "auto" and commit.signed)
    if should_sign:
        args.append("-S")
    env = os.environ.copy()
    env.update(
        {
            "GIT_AUTHOR_NAME": commit.author_name,
            "GIT_AUTHOR_EMAIL": commit.author_email,
            "GIT_AUTHOR_DATE": commit.author_date,
            "GIT_COMMITTER_NAME": commit.committer_name,
            "GIT_COMMITTER_EMAIL": commit.committer_email,
            "GIT_COMMITTER_DATE": commit.committer_date,
        }
    )
    result = git(args, input_text=commit.message, env=env)
    sha = result.stdout.strip()
    if not sha:
        raise SquashError("git commit-tree produced no commit")
    return sha


def build_new_history(plan: Plan, *, sign_mode: str = "auto") -> RewriteResult:
    """Create the rewritten commits and verify the final tree."""
    outcomes: list[RewriteOutcome] = []
    with temporary_index() as env:
        read_tree_into_index(plan.base.tree, env)
        previous_tree = plan.base.tree
        previous_sha = plan.base.sha
        for commit in plan.commits:
            applied_any = False
            for file_diff in plan.diffs[commit.sha].files:
                if file_diff.folded:
                    continue
                if file_diff.restricted:
                    apply_restricted_file(commit, file_diff, env)
                else:
                    merge_text_file(commit, file_diff, env)
                applied_any = True
            for fold in plan.folds_by_owner.get(commit.sha, []):
                if fold.hunk is None:
                    continue
                remove_index_lines(commit, fold.path, fold.owner_lines, env)
                applied_any = True
            tree = write_index_tree(env)
            if not applied_any or tree == previous_tree:
                outcomes.append(RewriteOutcome(commit, None))
                continue
            previous_sha = create_commit(commit, tree, previous_sha, sign_mode=sign_mode)
            previous_tree = tree
            outcomes.append(RewriteOutcome(commit, previous_sha))

    if previous_tree != plan.head.tree:
        raise SquashError("rewritten tree does not match the original HEAD tree")
    return RewriteResult(previous_sha, previous_tree, outcomes)


@dataclass
class MovedHunk:
    """A later hunk selected to move into an earlier commit."""

    source: str
    source_subject: str
    path: str
    header: str
    body: str


@dataclass
class LaterOutcome:
    """What happens to a later commit after a forward hunk squash."""

    sha: str
    subject: str
    new_sha: str | None


@dataclass
class SquashResult:
    """The rewritten history built for a forward hunk squash."""

    target: str
    new_target: str
    new_head: str
    moved: list[MovedHunk]
    later: list[LaterOutcome]


@dataclass
class SquashPlan:
    """Later hunks selected to move into a target commit."""

    target: Commit
    parent: str | None
    later: list[CommitDiff]


def diff_line_ranges(old: str, new: str) -> dict[str, list[tuple[int, int]]]:
    """Return old-side line ranges changed by *old*..*new* for each path."""
    result = git(
        ["diff", "--unified=0", "--no-color", "--no-ext-diff", old, new],
        check=False,
    )
    if result.returncode != 0:
        return {}
    ranges: dict[str, list[tuple[int, int]]] = {}
    path: str | None = None
    headers = False
    for line in result.stdout.splitlines():
        if line.startswith("diff --git "):
            headers = True
            path = None
        elif headers and line.startswith("--- "):
            old_path = line[4:]
            path = None if old_path == "/dev/null" else parse_diff_path(old_path)
        elif headers and line.startswith("+++ "):
            headers = False
            new_path = line[4:]
            if path is None and new_path != "/dev/null":
                path = parse_diff_path(new_path)
        elif line.startswith("@@ ") and path is not None:
            match = HUNK_RE.match(line)
            if not match:
                continue
            start = int(match.group(1))
            count = int(match.group(2)) if match.group(2) is not None else 1
            ranges.setdefault(path, []).append((start, start + max(count - 1, 0)))
    return ranges


def ranges_overlap(
    left: Sequence[tuple[int, int]],
    right: Sequence[tuple[int, int]],
) -> bool:
    """Return whether any two line ranges come within the context margin."""
    return any(
        left_start - LINE_MARGIN <= right_end and right_start - LINE_MARGIN <= left_end
        for left_start, left_end in left
        for right_start, right_end in right
    )


def first_parent_of(sha: str) -> str | None:
    """Return the first parent of *sha*, or None for a root commit."""
    fields = git(["rev-list", "--parents", "-n", "1", sha]).stdout.split()
    return fields[1] if len(fields) > 1 else None


def touching_commits(root: str, target: str, changed_from: str, changed_to: str) -> list[str]:
    """List commits after *target* touching lines changed in the given range."""
    set_root(root)
    edited = diff_line_ranges(changed_from, changed_to)
    if not edited:
        return []
    commits = git(["rev-list", "--reverse", f"{target}..HEAD"]).stdout.split()
    touching: list[str] = []
    for sha in commits:
        parent = first_parent_of(sha)
        if parent is None:
            continue
        touched = diff_line_ranges(parent, sha)
        if any(ranges_overlap(edited.get(path, []), ranges) for path, ranges in touched.items()):
            touching.append(sha)
    return touching


def first_parent_commits_after(target: str) -> list[str]:
    """Return linear commits after *target*, refusing merge history."""
    later_shas = git(["rev-list", "--reverse", f"{target}..HEAD"]).stdout.split()
    first_parent_shas = git(
        ["rev-list", "--first-parent", "--reverse", f"{target}..HEAD"]
    ).stdout.split()
    if later_shas != first_parent_shas:
        raise SquashError("cannot squash hunks across merge commits")
    return later_shas


def build_squash_plan(target_sha: str) -> SquashPlan:
    """Select later hunks whose old lines overlap the target commit's changes."""
    target = read_commit(target_sha)
    parent = target.parent
    parent_ref = parent
    if parent_ref is None:
        result = git(["hash-object", "-t", "tree", "/dev/null"])
        if result.returncode != 0:
            raise SquashError(result.stderr.strip() or "cannot inspect the root commit")
        parent_ref = result.stdout.strip()
    target_ranges = diff_line_ranges(parent_ref, target.sha)
    later: list[CommitDiff] = []
    for sha in first_parent_commits_after(target.sha):
        commit = read_commit(sha)
        files = commit_diff(commit).files
        for file_diff in files:
            if file_diff.restricted:
                continue
            ranges = target_ranges.get(file_diff.path)
            if not ranges:
                continue
            for hunk in file_diff.hunks:
                if ranges_overlap(ranges, [hunk.change_old_range]):
                    hunk.selected = True
        later.append(CommitDiff(commit, files))
    return SquashPlan(target, parent, later)


def build_move_plan(target_sha: str) -> SquashPlan:
    """Select later exact moved line blocks owned by the target commit.

    A move is a deletion hunk whose removed lines all blame to the target and
    an addition hunk in the same file and commit containing the identical line
    block. Mixed hunks are accepted only when their only deleted and added
    blocks are identical. Ambiguous duplicate blocks are left alone.
    """
    target = read_commit(target_sha)
    later: list[CommitDiff] = []
    for sha in first_parent_commits_after(target.sha):
        commit = read_commit(sha)
        files = commit_diff(commit).files
        for file_diff in files:
            if file_diff.restricted:
                continue
            deletions: list[tuple[DiffHunk, tuple[str, ...]]] = []
            additions: list[tuple[DiffHunk, tuple[str, ...]]] = []
            for hunk in file_diff.hunks:
                deleted_runs = hunk.line_runs("-")
                added_runs = hunk.line_runs("+")
                if not deleted_runs and not added_runs:
                    continue
                owners: set[str] = set()
                if hunk.deleted_lines:
                    blamed = blame_lines(commit.parent or "", file_diff.path, hunk.deleted_lines)
                    owners = {owner for owner, _line in blamed}
                if deleted_runs and added_runs:
                    if (
                        owners == {target.sha}
                        and len(deleted_runs) == 1
                        and len(added_runs) == 1
                        and deleted_runs[0] == added_runs[0]
                    ):
                        hunk.selected = True
                    continue
                if hunk.is_pure_removal and owners == {target.sha}:
                    if len(deleted_runs) == 1:
                        deletions.append((hunk, deleted_runs[0]))
                    continue
                if added_runs and not deleted_runs and len(added_runs) == 1:
                    additions.append((hunk, added_runs[0]))

            del_counts: dict[tuple[str, ...], int] = defaultdict(int)
            add_counts: dict[tuple[str, ...], int] = defaultdict(int)
            for _hunk, block in deletions:
                del_counts[block] += 1
            for _hunk, block in additions:
                add_counts[block] += 1
            for deletion_hunk, block in deletions:
                if del_counts[block] != 1 or add_counts[block] != 1:
                    continue
                addition_hunk = next(h for h, b in additions if b == block)
                deletion_hunk.selected = True
                addition_hunk.selected = True
        later.append(CommitDiff(commit, files))
    return SquashPlan(target, target.parent, later)


def plan_selected_hunks(plan: SquashPlan) -> list[MovedHunk]:
    """Return selected hunks in commit order for previewing."""
    moved: list[MovedHunk] = []
    for commit_diff in plan.later:
        commit = commit_diff.commit
        for file_diff in commit_diff.files:
            if file_diff.restricted:
                continue
            for hunk in file_diff.hunks:
                if hunk.selected:
                    moved.append(
                        MovedHunk(
                            commit.sha,
                            commit.subject,
                            file_diff.path,
                            hunk.header,
                            hunk.body,
                        )
                    )
    return moved


def run_index_apply(
    args: Sequence[str],
    patch: str,
    env: dict[str, str],
) -> subprocess.CompletedProcess[str]:
    """Apply *patch* to the temporary index."""
    return git(
        ["apply", "--cached", *args, "--whitespace=nowarn", "-"],
        input_text=patch,
        env=env,
        check=False,
    )


def replace_index_header(header: str, old_blob: str, new_blob: str, mode: str) -> str:
    """Rewrite a file header's index line for a partial patch."""
    line = f"index {old_blob}..{new_blob} {mode}\n"
    lines = header.splitlines(keepends=True)
    for index, existing in enumerate(lines):
        if existing.startswith("index "):
            lines[index] = line
            return "".join(lines)
    if lines and lines[0].startswith("diff --git "):
        lines.insert(1, line)
        return "".join(lines)
    return header


def apply_file_hunks(
    source_parent: str | None,
    file_diff: FileDiff,
    hunks: Sequence[DiffHunk],
    env: dict[str, str],
) -> None:
    """Apply selected or remaining hunks of one file to the temp index."""
    if file_diff.restricted:
        patch = file_diff.raw
    else:
        if not hunks:
            return
        patch = file_diff.header + "".join(hunk.text for hunk in hunks)
    result = run_index_apply([], patch, env)
    if result.returncode == 0:
        return
    if file_diff.restricted:
        result = run_index_apply(["--3way"], file_diff.raw, env)
        if result.returncode == 0:
            return
        detail = result.stderr.strip() or result.stdout.strip()
        raise SquashError(f"cannot apply {file_diff.path}: {detail}")

    if source_parent is None:
        raise SquashError(f"cannot apply {file_diff.path}: missing parent commit")
    with temporary_index() as base_env:
        read_tree_into_index(f"{source_parent}^{{tree}}", base_env)
        base_result = run_index_apply([], patch, base_env)
        if base_result.returncode != 0:
            raise SquashError(
                f"cannot reproduce hunk in {file_diff.path}: {base_result.stderr.strip()}"
            )
        patched_tree = write_index_tree(base_env)
    old_entry = tree_entry(source_parent, file_diff.path)
    new_entry = tree_entry(patched_tree, file_diff.path)
    if old_entry is None or new_entry is None:
        raise SquashError(f"cannot merge hunk in {file_diff.path}")
    old_mode, old_blob = old_entry
    new_mode, new_blob = new_entry
    header = replace_index_header(file_diff.header, old_blob, new_blob, new_mode or old_mode)
    merge_patch = header + "".join(hunk.text for hunk in hunks)
    result = run_index_apply(["--3way"], merge_patch, env)
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        raise SquashError(f"hunk in {file_diff.path} conflicts with earlier changes: {detail}")


def build_squash_history(plan: SquashPlan, *, sign_mode: str = "none") -> SquashResult:
    """Build the rewritten target and later commits for a forward hunk squash."""
    moved = plan_selected_hunks(plan)
    if not moved:
        raise SquashError("no later hunks touch this commit's lines")

    with temporary_index() as env:
        read_tree_into_index(plan.target.tree, env)
        for commit_diff in plan.later:
            commit = commit_diff.commit
            for file_diff in commit_diff.files:
                if file_diff.restricted:
                    continue
                selected = [hunk for hunk in file_diff.hunks if hunk.selected]
                if selected:
                    apply_file_hunks(commit.parent, file_diff, selected, env)
        new_target_tree = write_index_tree(env)

    new_target = create_commit(plan.target, new_target_tree, plan.parent, sign_mode=sign_mode)

    previous_tree = new_target_tree
    previous_sha = new_target
    later_outcomes: list[LaterOutcome] = []
    for commit_diff in plan.later:
        commit = commit_diff.commit
        with temporary_index() as env:
            read_tree_into_index(previous_tree, env)
            applied_any = False
            for file_diff in commit_diff.files:
                if file_diff.restricted:
                    apply_file_hunks(commit.parent, file_diff, [], env)
                    applied_any = True
                    continue
                selected = [hunk for hunk in file_diff.hunks if hunk.selected]
                remaining = [hunk for hunk in file_diff.hunks if not hunk.selected]
                if selected and not remaining:
                    continue
                if remaining:
                    apply_file_hunks(commit.parent, file_diff, remaining, env)
                    applied_any = True
            tree = write_index_tree(env) if applied_any else previous_tree
        if not applied_any or tree == previous_tree:
            later_outcomes.append(LaterOutcome(commit.sha, commit.subject, None))
            continue
        new_sha = create_commit(commit, tree, previous_sha, sign_mode=sign_mode)
        later_outcomes.append(LaterOutcome(commit.sha, commit.subject, new_sha))
        previous_tree = tree
        previous_sha = new_sha

    original_head_tree = git(["rev-parse", "HEAD^{tree}"]).stdout.strip()
    new_head_tree = git(["rev-parse", f"{previous_sha}^{{tree}}"]).stdout.strip()
    if new_head_tree != original_head_tree:
        raise SquashError("rewritten tree does not match the original HEAD tree")
    return SquashResult(plan.target.sha, new_target, previous_sha, moved, later_outcomes)


def ref_exists(ref: str) -> bool:
    """Return whether a fully qualified ref exists."""
    result = git(["show-ref", "--verify", "--quiet", ref], check=False)
    return result.returncode == 0


def unique_branch_name(base: str, *, now: float | None = None) -> str:
    """Return an unused branch name starting with *base*."""
    if not ref_exists(f"refs/heads/{base}"):
        return base
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
    candidate = f"{base}-{stamp}"
    suffix = 2
    while ref_exists(f"refs/heads/{candidate}"):
        candidate = f"{base}-{stamp}-{suffix}"
        suffix += 1
    return candidate
