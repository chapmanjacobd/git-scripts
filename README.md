# Git Scripts

Small Git workflow commands for reviewing, fixing, inspecting, and rearranging history.

The project contains 121 executable `git-*` commands, 8 shared Python helper modules, and the self-contained test suite.

Project home: <https://github.com/chapmanjacobd/git-scripts>

## Install

```sh
pip install git+https://github.com/chapmanjacobd/git-scripts
# or: uv tool install git+https://github.com/chapmanjacobd/git-scripts
```

Then use the scripts as Git subcommands:

```sh
git review
git conflicts
git edit
```

To run from a source checkout instead, add the unpacked directory to your `PATH`:

```sh
git clone https://github.com/chapmanjacobd/git-scripts
# or: unzip git-scripts.zip
export PATH="$PWD/git-scripts:$PATH"
```

### Fish completions

The source checkout includes Fish completions under `completions/fish/`. Add
that directory to `fish_complete_path` to autoload them:

```fish
set -a fish_complete_path /path/to/git-scripts/completions/fish
```

Both commands create a `git-scripts/` directory. Then use the scripts as Git subcommands:

```sh
git review
git conflicts
git edit
```

The layout is flat: scripts and their helper modules live together in the repository root, so the Python helpers import without installation. Tests live in the `tests/` subdirectory. To keep the commands available permanently, add the `export` line to your shell startup file or symlink the scripts into a directory already on `PATH`.

## Requirements

- Git
- Python 3.11+ for the commands
- Optional, depending on the commands used: `curl`, `difft`, `fzf`, `delta`, `gh`, `git-imerge`, and `less`

## Highlights

| Command | What it does |
| --- | --- |
| `git review` | Review unpushed commits, queue approvals, and push only the oldest approved run |
| `git edit` | Interactively edit the hunks in an existing commit |
| `git conflicts` | Interactive, per-conflict merge resolver; --keep-local resets the index and restores deleted files from HEAD. |
| `git absorb` | Collapse a commit range into a single commit |
| `git squash-fixups` | Squash `fixup!` commits, routing misplaced hunks to their targets |
| `git squash-removals` | Fold later removal hunks into the earlier commits that introduced them |
| `git squash-hunks` | Generic CLI for touching, moved, or removal hunk folding |
| `git copy` | Copy commits or ranges into another repository |
| `git move` | Move recent commits to another branch, worktree, or repository |
| `git audit` | Audit tracked code files across history |
| `git publish` | Publish approved HEAD snapshots to a separate public repository |
| `git tidy` | Clean up merged branches and stale state |
| `git xdiff` | Diff two repositories, refs, or directories with no shared history |

## Tests

From the unpacked directory:

```sh
python3 -m pip install -e '.[test]'
python3 -m pytest -n auto -q
```

The legacy `.test.sh` suites in `tests/` can also be run directly with `sh`.

## License

BSD Zero Clause (0BSD)

## All commands

| Command | Description |
| --- | --- |
| `git copy` | Copy commits into another repository. git copy -3 ~/other-repo             # last 3 commits -> ~/other-repo git copy main~2..main ~/other-repo   # a range |
| `git ignore` | Add repository-relative paths or patterns to the shared .gitignore; --local writes .git/info/exclude, --get downloads a template, and --untrack removes tracked paths from the index and commits the removal. |
| `git edit` | Interactively edit the hunks in a commit (default: HEAD). |
| `git create` | Create a branch. If the repository already has linked worktrees, create the branch in its own worktree instead of switching an existing chec |
| `git create-empty` | Create a new branch with an empty history and clean the working tree; --force discards uncommitted, untracked, and ignored files. |
| `git reword` | Replace the current commit message. |
| `git files` | Print changed paths from a commit, a revision range, or the working tree; --xy matches an exact two-letter status pair. |
| `git amend` | Fold newer commits into an older commit, keeping the older commit's message; --undo reverses the last amend, and --reset-author opens an identity-resetting rebase. |
| `git absorb` | Collapse a commit range into a single commit. |
| `git push-until` | Push only the commits reachable from <rev>, leaving later local commits unpushed. |
| `git merge-or-rebase` | Sync the current branch with <target>, preferring merge, then rebase, then git-imerge. |
| `git squash-fixups` | Squash ``fixup!`` commits into their targets, routing misplaced hunks. |
| `git squash-removals` | Fold later removal hunks into the earlier commits that introduced them. |
| `git squash-hunks` | Fold later hunks into an earlier commit using touching, moves, or removals strategy. |
| `git untracked` | Print untracked paths in the working tree. |
| `git ls` | List tracked files; --ignored lists ignored untracked files and --status filters ls-files by status letter. |
| `git difft` | Show a diff using difftastic (difft). |
| `git delete` | Delete a local branch even if it is not merged. |
| `git drop` | Remove commits from the current branch without adding a revert commit. |
| `git grep-branches` | Search the tip of every branch, or every commit reachable from them. |
| `git refs` | List refs sorted by author date. |
| `git renamed` | Print renamed paths in the working tree, a commit, or a revision range. Ranges walk history, so renames that were later changed or deleted a |
| `git rename` | Rename the current branch using the repository's branch-name convention. |
| `git review` | Review unpushed commits, queue approvals, and push them in order. |
| `git tidy` | Clean up merged branches, old stashes, stale worktrees, and imerge state. |
| `git tags` | List tags that contain the current commit; --delete removes tags locally and on origin. |
| `git audit` | Audit tracked code files across history, oldest commit first. |
| `git branch-review` | Review unmerged local branches and merge or delete each one. |
| `git diff-date` | Show history since a date and the diff at the commit before it. |
| `git fixup` | Create a fixup! commit for the selected commit. |
| `git log-incoming` | Show commits that are on <target> but not on HEAD, oldest first, ignoring commits whose patch is already on HEAD. |
| `git samelog` | Show a reflog with content-change and ahead/behind columns against a target. |
| `git sample-files` | Print random tracked text files that have not been sampled before; `--eligible`, `--sampled`, and `--unsampled` list matching files without changing state, while `--stats` shows counts. |
| `git pushf` | Force-push, but only when it is safe for the remote. |
| `git remotes` | List remotes with their URLs. |
| `git head` | Show the current commit. |
| `git main` | Print the remote's default branch, falling back to main. |
| `git abort` | Abort whichever Git operation (rebase, am, revert, cherry-pick, or merge) is in progress. |
| `git added` | Print added paths in the working tree, a commit, or a revision range. Ranges walk history, so paths added and later removed are still report |
| `git am-url` | Download a patch from <url>.patch and apply it with git am. |
| `git branch-sync` | Show each local branch's relationship to its configured upstream. |
| `git changes` | Show one commit the way GitHub's PR "Files changed" tab does when a commit is selected: a per-file summary followed by the diff against the  |
| `git checkpoint` | Name the stash so an interrupted or forgotten checkpoint stays findable. |
| `git conflicts` | Interactive, per-conflict merge resolver; --keep-local resets the index and restores deleted files from HEAD. |
| `git continue` | Continue the in-progress rebase, am, revert, cherry-pick, merge, or git-imerge. |
| `git deleted` | Print deleted paths in the working tree, a commit, or a revision range. Ranges walk history, so paths deleted and later restored are still r |
| `git divergent` | Show commits or patches unique to HEAD and a target branch (--diff for patches). |
| `git file-history` | Follow a path through its full history, including renames. |
| `git for` | Run a command in each direct child Git repository of a directory. Only direct child directories containing .git (a directory or a worktree |
| `git hash-before-date` | Print the last commit before a date. |
| `git ignored` | Print ignored paths in the working tree. A directory that is ignored as a whole is reported as one entry instead of every file inside it. |
| `git lg` | Show a compact graph log. |
| `git originhead` | Print the origin default branch's commit SHA. |
| `git pushall` | Push to every configured remote, continuing after a remote fails. |
| `git root` | Print the root commit of the current history. |
| `git unmerged` | Print unmerged (conflicted) paths in the working tree. |
| `git url` | Print the web URL for a path at the current branch. |
| `git tagged` | Describe the current commit by its exact tag. |
| `git daemon` | Export the current repository over the git:// daemon. |
| `git keep` | Track only a .gitignore in a directory, so its contents stay untracked. |
| `git utccommit` | Commit with the current UTC time as the author date. |
| `git changelog` | List commit subjects since the latest tag, oldest first. |
| `git commits` | Count commits reachable from HEAD. |
| `git difflog` | Show commit patches with per-file statistics. |
| `git hash` | Print the current commit hash. |
| `git whoami` | Print the configured commit identity. |
| `git add-skip-whitespace` | Stage the current diff while ignoring whitespace-only changes. |
| `git applyhead` | Apply a patch to an isolated index and commit it to HEAD. |
| `git branch-from` | Create a local branch from a fork's branch on GitHub, e.g. the URL you get from browsing a branch in the web UI: |
| `git check-prs` | Check authored GitHub pull requests for merge conflicts. |
| `git checkout-fzf` | Pick a local branch with fzf and check it out. |
| `git clone-selective` | Clone a repository sparsely into ./selective and check out the given paths. |
| `git commit-time` | %cI is strict ISO 8601 with the committer's timezone, which git commits-since (and `git log --since`) accepts directly. |
| `git commits-since` | List commits since a date or time. |
| `git copied` | Print copied paths in the working tree, a commit, or a revision range. Ranges walk history, so copies later removed are still reported. Old  |
| `git diff-blame` | Render diff hunks with blame metadata for old and current lines. |
| `git diff-branch` | Diff the current branch against a base branch (default: git main); --all diffs every remote branch and --name-status lists changed files. |
| `git diff-filter` | Show only added or deleted diff lines, or hide lines that only moved. |
| `git eol-ignore` | Disable end-of-line conversion and text detection in the current repository; --reset refreshes end-of-line conversion for the given paths. |
| `git file` | Show a file's contents at a commit: git file <commit> <path>. |
| `git filesize-diff` | Show file size changes between two commits or the index and a commit. |
| `git format` | Normalize Git config files, including `.gitmodules`, with semantic verification. |
| `git index-reset` | Rebuild the index from HEAD and mark modified files skip-worktree. |
| `git is-ignored` | Print the ignore rule that matches each path. |
| `git maintenance-aggressive` | Run Git maintenance gc, commit-graph, and incremental-repack tasks. |
| `git maintenance-register` | Register the repository for scheduled Git maintenance. |
| `git merge-stats` | Show merge counts and percentages by author. |
| `git modified` | Print modified paths in the working tree, a commit, or a revision range. Ranges walk history, so changes later reverted are still reported. |
| `git path` | Print paths relative to the repository root. |
| `git move` | Move recent commits to another branch, worktree, or repository. git move other-branch               # move HEAD to a local branch git move -3 ../other-repo             # move the last 3 commits to another repo git move HEAD ../worktree            # move HEAD to a worktree's branch git move HEAD ../repo:target-branch  # move HEAD to a named branch in another repo |
| `git pop` | Move the current commit onto a new branch and reset HEAD to its parent. |
| `git publish` | Publish approved HEAD snapshots to a separate public repository. |
| `git push-nothing` | Configure origin as a disabled remote that cannot push or fetch. |
| `git rebranch` | Rebase a branch onto the default branch, choosing which stacked branches to keep. |
| `git rebranch-commits` | safety: working tree must be clean before switching branches / hard resets |
| `git rebranch-unstaged` | Move uncommitted changes from main onto a new branch and commit them. |
| `git recent` | Show each commit's diff against its parents. |
| `git reclone` | Recreate the current repository's history in ../newrepo with fast-import. |
| `git remote-ssh` | Rewrite a GitHub, GitLab, or Bitbucket origin URL from HTTPS to SSH. |
| `git remote-use-https` | Update the origin remote URL to use https:// instead of git@. |
| `git restore-modified` | Show the diff and discard unstaged modifications to tracked files. |
| `git same` | Exit 0 when two refs have the same content, regardless of history. git same HEAD 7038c1b       # same tree as that commit? |
| `git select-commit` | Pick a commit with fzf, skipping fixup, squash, and amend commits. |
| `git serve` | Remove origin and allow pushes into the current repository. |
| `git size` | Show repository object counts and disk usage. |
| `git ssh-copy-diff` | Apply the uncommitted diff from the same path on a remote host. |
| `git ssh-copy-diff-staged` | Apply the staged diff from the same path on a remote host. |
| `git todo` | Show TODO lines added relative to main. |
| `git todos` | Show TODO lines in tracked files with git blame. |
| `git typechanged` | Print type-changed paths in the working tree, a commit, or a revision range. Ranges walk history, so type changes later reverted are still r |
| `git undelete` | Restore a deleted file from the commit before its deletion; --pick chooses one with fzf. |
| `git unpushed` | List commits on local branches that are not on any remote. |
| `git unstage` | Stash staged changes by default; --rm/-d discards them, and --keep only removes their staged status. |
| `git upstream` | Set the upstream of a local branch to origin/<branch>. |
| `git wip-message` | Suggest a commit message from staged changes or a commit (default: HEAD). git commit -m "$(git wip-message --staged)" |
| `git wt` | Manage linked worktrees with create, switch, delete, clean, and merge subcommands. |
| `git xcherry` | List commits whose changes are missing from another repository. |
| `git xdiff` | Diff two repositories, refs, or directories that share no history. |
| `git xls` | List a tree in another repository, ref, or directory. |
| `git xnames` | Compare the paths and object ids of two repositories, refs, or directories. |
| `git xwhere` | Find which repositories, refs, or directories contain a given file content. |
