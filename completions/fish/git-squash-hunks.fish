complete -c git-squash-hunks -f
complete -c git-squash-hunks -n '__fish_use_subcommand' -a 'touching moves removals' -d 'Hunk folding strategy'
complete -c git-squash-hunks -n '__fish_seen_subcommand_from touching moves removals' -a '(__fish_git_custom_revisions)' -d 'Target or base commit'
complete -c git-squash-hunks -s n -l dry-run -d 'Print the plan without prompting or rewriting'
complete -c git-squash-hunks -l sign -x -a 'auto all none' -d 'Sign rewritten commits'
complete -c git-squash-hunks -l no-sign -d 'Do not sign rewritten commits'
complete -c git-squash-hunks -s y -l yes -d 'Do not prompt for confirmation'
complete -c git-squash-hunks -l no-backup -d 'Do not create a backup branch'
complete -c git-squash-hunks -s v -l verbose -d 'Log more detail; repeat for git commands'
