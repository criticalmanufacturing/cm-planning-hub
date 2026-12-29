#!/usr/bin/env bash
# Creates a git worktree under .claude/worktrees and copies the repo's .env into it.
#
# Usage: tools/create-worktree.sh <folder> <branch>
#
#   <folder>  folder name under .claude/worktrees (no '/')
#   <branch>  new branch, created from the current HEAD
#
# Does nothing if the worktree folder already exists.
set -euo pipefail

if [[ $# -ne 2 || -z $1 || $1 == */* || $1 == . || $1 == .. || -z $2 ]]; then
    echo "Usage: $0 <folder> <branch>   (<folder> is a name without '/')" >&2
    exit 1
fi

name=$1
branch=$2
git check-ref-format --branch "$branch" >/dev/null

# The main checkout, even when the script is run from inside another worktree.
git_dir=$(git rev-parse --path-format=absolute --git-common-dir)
repo_root=$(dirname "$git_dir")
worktree="$repo_root/.claude/worktrees/$name"

if [[ -e $worktree ]]; then
    echo "Worktree already exists, nothing to do: $worktree"
    exit 0
fi

git worktree add -b "$branch" "$worktree"

if [[ -f $repo_root/.env ]]; then
    cp -p "$repo_root/.env" "$worktree/.env"
    echo "Copied .env to the worktree."
else
    echo "Warning: $repo_root/.env not found, nothing copied." >&2
fi

echo "Worktree ready: $worktree (branch $branch)"
