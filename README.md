# Git Scripts

Small Git workflow commands for reviewing, fixing, inspecting, and rearranging history.

The project contains 139 executable `git-*` commands, the `gitconfig.format` helper, 6 shared Python helper modules, and the self-contained test suite.

Project home: <https://github.com/chapmanjacobd/git-scripts>

## Install

Clone the repository or unzip a release archive, then add the unpacked directory to your `PATH`:

```sh
git clone https://github.com/chapmanjacobd/git-scripts
# or: unzip git-scripts.zip
export PATH="$PWD/git-scripts:$PATH"
```

Both commands create a `git-scripts/` directory. Then use the scripts as Git subcommands:

```sh
git review
git conflicts
git edit
```

The layout is flat: scripts and their helper modules live together in the repository root, so the Python helpers import without installation. To keep the commands available permanently, add the `export` line to your shell startup file or symlink the scripts into a directory already on `PATH`.

## Requirements

- Git
- Python 3.11+ for the Python commands
- Fish for the Fish commands
- Optional, depending on the commands used: `curl`, `difft`, `fzf`, `delta`, `gh`, `git-imerge`, and `less`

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

BSD Zero Clause (0BSD), see `LICENSE`. Third-party scripts and personal host-specific helpers are not included in this repository; in particular `git-quick-stats` is MIT-licensed by Lukáš Mešťan and is not redistributed here.

## All commands

| Command | Description |
| --- | --- |
| `git copy` | Copy commits into another repository. git copy -3 ~/other-repo             # last 3 commits -> ~/other-repo git copy main~2..main ~/other-repo   # a range |
| `git ignore` | Add repository-relative paths or patterns to the shared .gitignore; --untrack also removes tracked paths from the index and commits the removal. |
| `git edit` | Interactively edit the hunks in a commit (default: HEAD). |
| `git create` | Create a branch. If the repository already has linked worktrees, create the branch in its own worktree instead of switching an existing chec |
| `git reword` | Replace the current commit message. |
| `git files` | Print changed paths from a commit, a revision range, or the working tree. A single commit means the changes introduced by that commit. Range |
| `git amend` | Fold newer commits into an older commit, keeping the older commit's message. |
| `git ignore-local` | Add paths or patterns to this repository's local exclude file; --untrack also removes tracked paths from the index and commits the removal. |
| `git absorb` | Collapse a commit range into a single commit. |
| `git push-until` | Push only the commits reachable from <rev>, leaving later local commits unpushed. |
| `git merge-or-rebase` | Sync the current branch with <target>, preferring merge, then rebase, then git-imerge. |
| `git squash-fixups` | Squash ``fixup!`` commits into their targets, routing misplaced hunks. |
| `git untracked` | Print untracked paths in the working tree. |
| `git difft` | Show a diff using difftastic (difft). |
| `git delete` | Delete a local branch even if it is not merged. |
| `git drop` | Remove commits from the current branch without adding a revert commit. |
| `git grep-branches` | Search the tip of every branch, or every commit reachable from them. |
| `git refs` | List refs sorted by author date. |
| `git renamed` | Print renamed paths in the working tree, a commit, or a revision range. Ranges walk history, so renames that were later changed or deleted a |
| `git rename` | Compatibility wrapper; canonical name is git-branch-rename. |
| `git check-conflicts` | Check authored GitHub pull requests for merge conflicts. |
| `git tidy` | Clean up merged branches, old stashes, stale worktrees, and imerge state. |
| `git tags` | List tags that contain the current commit. |
| `git ls` | List tracked files. |
| `git apply-cherry` | Start an interactive rebase at HEAD to reorder, squash, or reword commits. |
| `git audit` | Audit tracked code files across history, oldest commit first. |
| `git branch-review` | Review unmerged local branches and merge or delete each one. |
| `git changed-files` | Show files changed relative to the default branch. |
| `git diff-date` | Show history since a date and the diff at the commit before it. |
| `git fixup` | Create a fixup! commit for the selected commit. |
| `git ignore-get` | Download a .gitignore template from GitHub into .gitignore. |
| `git is-ignored` | Print the ignore rule that matches each path. |
| `git log-divergent` | Show the commits that are only on HEAD and only on a target branch. |
| `git log-incoming` | Show commits that are on <target> but not on HEAD, oldest first, ignoring commits whose patch is already on HEAD. |
| `git samelog` | Show a reflog with content-change and ahead/behind columns against a target. |
| `git sample-files` | Print random tracked text files that have not been sampled before. |
| `git tag-delete` | Delete a local tag and push the deletion to origin. |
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
| `git conflicts` | Interactive, per-conflict merge resolver. |
| `git continue` | Continue the in-progress rebase, am, revert, cherry-pick, merge, or git-imerge. |
| `git deleted` | Print deleted paths in the working tree, a commit, or a revision range. Ranges walk history, so paths deleted and later restored are still r |
| `git diff-branches` | Diff each remote branch against the working tree (or given paths). |
| `git diff-divergent` | Show the patches of commits unique to HEAD and to a target branch. |
| `git file-history` | Follow a path through its full history, including renames. |
| `git for` | Run a command in each direct child Git repository of a directory. Only direct child directories containing .git (a directory or a worktree |
| `git hash-before-date` | Print the last commit before a date. |
| `git ignored` | Print ignored paths in the working tree. A directory that is ignored as a whole is reported as one entry instead of every file inside it. |
| `git lg` | Show a compact graph log. |
| `git originhead` | Print the origin default branch's commit SHA. |
| `git pushall` | Push to every configured remote, continuing after a remote fails. |
| `git review` | Review unpushed commits, queue approvals, and push them in order. |
| `git root` | Print the root commit of the current history. |
| `git unmerged` | Print unmerged (conflicted) paths in the working tree. |
| `git diff-added` | Show only added lines from a diff. |
| `git status-filter` | Print git status paths whose two status letters match X and Y. |
| `git diff-deleted` | Show only deleted lines from a diff. |
| `git url` | Print the web URL for a path at the current branch. |
| `git diff-ignore-moved` | Show a diff while hiding lines that only moved. |
| `git tagged` | Describe the current commit by its exact tag. |
| `git daemon` | Export the current repository over the git:// daemon. |
| `git keep` | Track only a .gitignore in a directory, so its contents stay untracked. |
| `git utccommit` | Commit with the current UTC time as the author date. |
| `git changelog` | List commit subjects since the latest tag, oldest first. |
| `git commits` | Count commits reachable from HEAD. |
| `git difflog` | Show commit patches with per-file statistics. |
| `git hash` | Print the current commit hash. |
| `git ls-filter` | Print git ls-files entries with a matching status letter. |
| `git whoami` | Print the configured commit identity. |
| `git add-skip-whitespace` | Stage the current diff while ignoring whitespace-only changes. |
| `git amend-undo` | Move HEAD back to the commit before the most recent amend, leaving its changes staged. |
| `git applyhead` | Apply a patch to an isolated index and commit it to HEAD. |
| `git branch-from` | Create a local branch from a fork's branch on GitHub, e.g. the URL you get from browsing a branch in the web UI: |
| `git branch-rename` | Rename the current branch using the repository's branch-name convention. |
| `git checkout-fzf` | Pick a local branch with fzf and check it out. |
| `git clone-selective` | Clone a repository sparsely into ./selective and check out the given paths. |
| `git commit-time` | %cI is strict ISO 8601 with the committer's timezone, which git commits-since (and `git log --since`) accepts directly. |
| `git commits-since` | List commits since a date or time. |
| `git conflicts-keep-local` | Reset the index and restore deleted files from HEAD. |
| `git copied` | Print copied paths in the working tree, a commit, or a revision range. Ranges walk history, so copies later removed are still reported. Old  |
| `git diff-blame` | Render diff hunks with blame metadata for old and current lines. |
| `git diff-branch` | Diff the current branch against a base branch (default: git main). |
| `git edit-conflicts` | Open every unmerged file in the configured Git editor. |
| `git eol-ignore` | Disable end-of-line conversion and text detection in the current repository. |
| `git file` | Show a file's contents at a commit: git file <commit> <path>. |
| `git filesize-diff` | Show file size changes between two commits or the index and a commit. |
| `gitconfig.format` | Normalize git-config-syntax files with Git semantic verification. |
| `git index-reset` | Rebuild the index from HEAD and mark modified files skip-worktree. |
| `git ls-ignored` | List ignored untracked files. |
| `git maintenance-aggressive` | Run Git maintenance gc, commit-graph, and incremental-repack tasks. |
| `git maintenance-register` | Register the repository for scheduled Git maintenance. |
| `git merge-stats` | Show merge counts and percentages by author. |
| `git modified` | Print modified paths in the working tree, a commit, or a revision range. Ranges walk history, so changes later reverted are still reported. |
| `git path` | Print paths relative to the repository root. |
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
| `git reset-author` | Interactively amend commits to reset author and committer identity. |
| `git reset-eol` | Refresh end-of-line conversion for the given paths. |
| `git restore-modified` | Show the diff and discard unstaged modifications to tracked files. |
| `git rm-staged` | Reverse the staged diff in the working tree. |
| `git same` | Exit 0 when two refs have the same content, regardless of history. git same HEAD 7038c1b       # same tree as that commit? |
| `git select-commit` | Pick a commit with fzf, skipping fixup, squash, and amend commits. |
| `git serve` | Remove origin and allow pushes into the current repository. |
| `git size` | Show repository object counts and disk usage. |
| `git ssh-copy-diff` | Apply the uncommitted diff from the same path on a remote host. |
| `git ssh-copy-diff-staged` | Apply the staged diff from the same path on a remote host. |
| `git todo` | Show TODO lines added relative to main. |
| `git todos` | Show TODO lines in tracked files with git blame. |
| `git typechanged` | Print type-changed paths in the working tree, a commit, or a revision range. Ranges walk history, so type changes later reverted are still r |
| `git undelete` | Restore a deleted file from the commit before its deletion. |
| `git undelete-something` | Pick a deleted file with fzf and restore it from the commit before deletion. |
| `git unpushed` | List commits on local branches that are not on any remote. |
| `git upstream` | Set the upstream of a local branch to origin/<branch>. |
| `git wip-message` | Suggest a commit message from staged changes or a commit (default: HEAD). git commit -m "$(git wip-message --staged)" |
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
