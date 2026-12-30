# Git Scripts

Small Git workflow commands for reviewing, fixing, inspecting, and rearranging history.

This archive contains 140 executable `git-*` commands, 6 shared Python helper modules, and the self-contained test suite.
Built from `chapmanjacobd/computer` commit `a57351c3cbad608998be9f68c46b65e70b05b019` on 2026-12-30.

## Install

Unzip the archive and put the directory on your `PATH`:

```sh
unzip git-scripts.zip
export PATH="$PWD/git-scripts:$PATH"
```

Then use them as Git subcommands:

```sh
git review
git conflicts
git edit
```

The archive is flat: scripts live beside their modules so the Python helpers import without installation. To keep the commands available permanently, add the directory to your shell startup files or symlink the scripts into a directory already on `PATH`.

## Requirements

- Git
- Python 3 for the Python commands
- Fish for the Fish commands
- Optional: `fzf`, `delta`, `gh`, and `git-imerge` for commands that use them

## Highlights

| Command | What it does |
| --- | --- |
| `git review` | Review unpushed commits, queue approvals, and push only the oldest approved run |
| `git edit` | Interactively edit the hunks in an existing commit |
| `git conflicts` | Resolve merge conflicts one at a time with previews |
| `git absorb` | Collapse a commit range into a single commit |
| `git squash-fixups` | Squash `fixup!` commits, routing misplaced hunks to their targets |
| `git copy` | Copy commits or ranges into another repository |
| `git audit` | Audit tracked code files across history |
| `git publish` | Publish approved HEAD snapshots to a separate public repository |
| `git tidy` | Clean up merged branches and stale state |
| `git xdiff` | Diff two repositories, refs, or directories with no shared history |

## Tests

From the unpacked directory:

```sh
python3 -m pytest -q
```

Some tests require `fish`; they skip when it is unavailable.

## License

BSD Zero Clause (0BSD), see `LICENSE`. Third-party scripts and personal host-specific helpers are not included in this archive; in particular `git-quick-stats` is MIT-licensed by Lukáš Mešťan and is not redistributed here.

## All commands

| Command | Description |
| --- | --- |
| `git abort` | Abort whichever operation is in progress. The state markers under the git directory identify the operation, so we run one abort command inst |
| `git absorb` | Collapse a commit range into a single commit. |
| `git add-skip-whitespace` | _No description._ |
| `git added` | Print added paths in the working tree, a commit, or a revision range. Ranges walk history, so paths added and later removed are still report |
| `git am-url` | _No description._ |
| `git amend` | Fold newer commits into an older commit, keeping the older commit's message. |
| `git amend-undo` | _No description._ |
| `git apply-cherry` | Start an interactive rebase at HEAD to reorder, squash, or reword commits. |
| `git applyhead` | Isolate the index so a failed or interrupted apply leaves the real one alone. Resolve it with --path-format=absolute: a relative GIT_INDEX_F |
| `git audit` | Audit tracked code files across history, oldest commit first. |
| `git branch-from` | Create a local branch from a fork's branch on GitHub, e.g. the URL you get from browsing a branch in the web UI: |
| `git branch-rename` | Rename the current branch using the repository's branch-name convention. |
| `git branch-review` | _No description._ |
| `git branch-sync` | _No description._ |
| `git changed-files` | Show files changed relative to the default branch. |
| `git changelog` | _No description._ |
| `git changes` | Show one commit the way GitHub's PR "Files changed" tab does when a commit is selected: a per-file summary followed by the diff against the  |
| `git check-conflicts` | Check authored GitHub pull requests for merge conflicts. |
| `git checkout-fzf` | _No description._ |
| `git checkpoint` | Name the stash so an interrupted or forgotten checkpoint stays findable. |
| `git clone-selective` | _No description._ |
| `git commit-time` | %cI is strict ISO 8601 with the committer's timezone, which git commits-since (and `git log --since`) accepts directly. |
| `git commits` | Count commits reachable from HEAD. |
| `git commits-since` | _No description._ |
| `git conflicts` | Interactive, per-conflict merge resolver. |
| `git conflicts-keep-local` | _No description._ |
| `git continue` | An incremental merge keeps its state under refs/imerge. Continue it, and finish it once the last pairwise conflict has been resolved. |
| `git copied` | Print copied paths in the working tree, a commit, or a revision range. Ranges walk history, so copies later removed are still reported. Old  |
| `git copy` | Copy commits into another repository. git copy -3 ~/phone             # last 3 commits -> ~/phone git copy main~2..main ~/phone   # a range |
| `git create` | Create a branch. If the repository already has linked worktrees, create the branch in its own worktree instead of switching an existing chec |
| `git daemon` | _No description._ |
| `git delete` | Delete a local branch even if it is not merged. |
| `git deleted` | Print deleted paths in the working tree, a commit, or a revision range. Ranges walk history, so paths deleted and later restored are still r |
| `git diff-added` | Show only added lines from a diff. |
| `git diff-blame` | Render diff hunks with blame metadata for old and current lines. |
| `git diff-branch` | _No description._ |
| `git diff-branches` | Defined via `source` |
| `git diff-date` | _No description._ |
| `git diff-deleted` | Show only deleted lines from a diff. |
| `git diff-divergent` | Show the patches of commits unique to HEAD and to a target branch. |
| `git diff-ignore-moved` | Show a diff while hiding lines that only moved. |
| `git difflog` | Show a patch with per-file statistics. |
| `git difft` | Show a patch with per-file statistics. |
| `git drop` | Remove commits from the current branch without adding a revert commit. |
| `git edit` | Interactively edit the hunks in a commit (default: HEAD). |
| `git edit-conflicts` | Open every unmerged file in the configured Git editor. |
| `git eol-ignore` | _No description._ |
| `git file` | Defined via `source` |
| `git file-history` | Follow a path through its full history, including renames. |
| `git files` | Print changed paths from a commit, a revision range, or the working tree. A single commit means the changes introduced by that commit. Range |
| `git filesize-diff` | Show file size changes between two commits or the index and a commit. |
| `git fixup` | git push |
| `git for` | Run a command in each direct child Git repository of a directory. Only direct child directories containing .git (a directory or a worktree |
| `git grep-branches` | Search the tip of every branch, or every commit reachable from them. |
| `git hash` | git write-tree git rev-parse (git rev-parse HEAD)^{tree} |
| `git hash-before-date` | Defined via `source` git diff (git hash-before-date Oct 10) |
| `git head` | Show the current commit. |
| `git ignore` | Add repository-relative paths or patterns to the shared .gitignore. |
| `git ignore-get` | Download beside the target and rename it into place. A same-directory rename is atomic even when the system temp directory is another filesy |
| `git ignore-local` | Add paths or patterns to this repository's local exclude file. |
| `git ignored` | Print ignored paths in the working tree. A directory that is ignored as a whole is reported as one entry instead of every file inside it. |
| `git index-reset` | _No description._ |
| `git is-ignored` | Print the ignore rule that matches each path. |
| `git keep` | Track only a .gitignore in a directory, so its contents stay untracked. |
| `git lg` | Show a compact graph log. |
| `git log-divergent` | Show the commits that are only on HEAD and only on a target branch. |
| `git log-incoming` | Show commits that are on <target> but not on HEAD, oldest first, ignoring commits whose patch is already on HEAD. |
| `git ls` | _No description._ |
| `git ls-filter` | Strip status char and the following space |
| `git ls-ignored` | _No description._ |
| `git main` | Print the remote's default branch, falling back to main. |
| `git maintenance-aggressive` | _No description._ |
| `git maintenance-register` | _No description._ |
| `git merge-or-rebase` | Sync the current branch with <target>, preferring merge because it never rewrites history. A merge is cheaper to reason about, so it wins wh |
| `git merge-stats` | Show merge counts and percentages by author. |
| `git modified` | Print modified paths in the working tree, a commit, or a revision range. Ranges walk history, so changes later reverted are still reported. |
| `git originhead` | Print the origin default branch's commit SHA, resolved like zg. |
| `git path` | If it doesn't exist, treat "/foo" as repo-root relative |
| `git pop` | derive branch name from commit message if not provided |
| `git publish` | Publish approved HEAD snapshots to a separate public repository. |
| `git push-nothing` | _No description._ |
| `git push-until` | Push only the commits reachable from <rev>, leaving later local commits unpushed. |
| `git pushall` | Push to every configured remote, continuing after a remote fails. |
| `git pushf` | Force-push, but only when it is safe for the remote. |
| `git rebranch` | _No description._ |
| `git rebranch-commits` | safety: working tree must be clean before switching branches / hard resets |
| `git rebranch-unstaged` | Defined in /tmp/fish.CLcaOC/gitMoveToNewBranch.fish @ line 2 |
| `git recent` | _No description._ |
| `git reclone` | Defined via `source` |
| `git refs` | List refs sorted by author date. |
| `git remote-ssh` | _No description._ |
| `git remote-use-https` | Update the origin remote URL to use https:// instead of git@. |
| `git remotes` | List remotes with their URLs. |
| `git rename` | Compatibility wrapper; canonical name is git-branch-rename. |
| `git renamed` | Print renamed paths in the working tree, a commit, or a revision range. Ranges walk history, so renames that were later changed or deleted a |
| `git reset-author` | _No description._ |
| `git reset-eol` | The two steps only refresh the index/worktree; print the recovery command before the temporary staged deletions so an interrupt is explicabl |
| `git restore-modified` | _No description._ |
| `git review` | Review unpushed commits, queue approvals, and push them in order. |
| `git reword` | Replace the current commit message. |
| `git rm-staged` | _No description._ |
| `git root` | _No description._ |
| `git same` | Exit 0 when two refs have the same content, regardless of history. git same HEAD 7038c1b       # same tree as that commit? |
| `git samelog` | Show a reflog with content-change and ahead/behind columns against a target. |
| `git sample-files` | Print random tracked text files that have not been sampled before. |
| `git select-commit` | _No description._ |
| `git serve` | _No description._ |
| `git size` | _No description._ |
| `git squash-fixups` | Squash ``fixup!`` commits into their targets, routing misplaced hunks. |
| `git ssh-copy-diff` | Apply the uncommitted diff from the same path on a remote host. |
| `git ssh-copy-diff-staged` | Apply the staged diff from the same path on a remote host. |
| `git status-filter` | usage: git-status-filter X Y [git-status-args...] |
| `git tag-delete` | _No description._ |
| `git tagged` | Describe the current commit by its exact tag. |
| `git tags` | List tags that contain the current commit. |
| `git tidy` | _No description._ |
| `git todo` | _No description._ |
| `git todos` | _No description._ |
| `git typechanged` | Print type-changed paths in the working tree, a commit, or a revision range. Ranges walk history, so type changes later reverted are still r |
| `git undelete` | Restore a deleted file from the commit before its deletion. |
| `git undelete-something` | _No description._ |
| `git unmerged` | Print unmerged (conflicted) paths in the working tree. |
| `git unpushed` | git log --branches --not --remotes --oneline --decorate |
| `git untrack` | Name the stash and show its commit so an interrupted pull is recoverable. Only a stash created by this run is restored later; an older stash |
| `git untracked` | Print untracked paths in the working tree. |
| `git upstream` | _No description._ |
| `git url` | Defined via `source` |
| `git utccommit` | Commit with the current UTC time as the author date. |
| `git whoami` | Print the configured commit identity. |
| `git wip-message` | Suggested usage: git commit -m "$(git wip-message --staged)" |
| `git worktree-clean` | Remove every linked worktree that git will remove without --force, then switch the main checkout to the default branch. Prints the main chec |
| `git worktree-create` | Create a branch in a new linked worktree under ~/.git-worktrees and print the worktree path on stdout so callers can cd into it. |
| `git worktree-delete` | Delete worktrees. From the main checkout, multi-select linked worktrees with fzf. From inside a linked worktree, force-remove that worktree. |
| `git worktree-merge` | Merge a worktree branch into the main checkout and remove the worktree. |
| `git worktree-switch` | Pick a worktree with fzf and print its path on stdout so callers can cd into it. Pass a query as the first argument to prefill the filter. |
| `git xcherry` | List commits whose changes are missing from another repository. |
| `git xdiff` | Diff two repositories, refs, or directories that share no history. |
| `git xls` | List a tree in another repository, ref, or directory. |
| `git xnames` | Compare the paths and object ids of two repositories, refs, or directories. |
| `git xwhere` | Find which repositories, refs, or directories contain a given file content. |
