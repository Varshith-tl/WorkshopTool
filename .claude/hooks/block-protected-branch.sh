#!/usr/bin/env bash
# PreToolUse hook: block edits to protected branches.
# Protected branches are defined in main|develop|integration (pipe-separated).
# Customize by updating the case pattern below.
set -e
BRANCH=$(git branch --show-current 2>/dev/null)
case "$BRANCH" in
  main|develop|integration)
    printf '{"block": true, "message": "Direct edits to %s are blocked. Branch off main: git switch -c feature/your-feature main"}\n' "$BRANCH" >&2
    exit 2
    ;;
esac
exit 0
