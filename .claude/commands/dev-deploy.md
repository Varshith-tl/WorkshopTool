---
name: dev-deploy
description: Promote integration → develop. Opens a PR for review; merge triggers the dev environment deploy.
---

You are promoting integration to the dev environment.

## Step 1 — Gather commits ahead of develop

```bash
git fetch origin
git log origin/develop..origin/integration --oneline
```

If no commits, abort: "Nothing to promote — integration is already merged into develop."

## Step 2 — Open the promotion PR

```bash
gh pr create \
  --base develop \
  --head integration \
  --title "chore(deploy): promote integration to develop — {date}" \
  --body "$(cat <<'EOF'
## Commits
{one-line-per-commit list from Step 1}

## Checklist
- [ ] All PRs merged to integration have passing CI
- [ ] No open BLOCK issues from code-reviewer
- [ ] Dev environment smoke test after merge
EOF
)"
```

## Step 3 — Report

Print the PR URL. The merge itself is a manual human step.

Note: merging this PR triggers the dev environment deploy pipeline (the push to `develop`).

## Step 4 — After the merge: the smoke test is not a checkbox

**Invoke the `superpowers:verification-before-completion` skill** before anyone says the dev deploy worked.

> NO COMPLETION CLAIMS WITHOUT FRESH VERIFICATION EVIDENCE.

Actually hit the deployed environment — the health endpoint, one real read path, one real write path. Read the responses. "The pipeline went green" verifies that the pipeline ran, not that the app works. A deploy is verified by observing the deployed thing, not by observing the deployer.

Record what you observed in the ticket's `## Verification Log`.

---

## Notes for Claude

- This is advisory CI. Do not merge automatically.
- Direct pushes to develop are blocked by the protected-branch hook.
- Never report a deploy as successful on the strength of a green pipeline alone.
