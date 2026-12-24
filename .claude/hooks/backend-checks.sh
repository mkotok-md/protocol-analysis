#!/usr/bin/env bash
# Stop hook: when Claude finishes a turn, run Ruff, MyPy and Pytest on the backend.
# On failure it exits 2, which keeps Claude working and shows it the errors.
# It skips when backend/ has no uncommitted changes and no commits beyond main,
# and blocks at most once in a row (stop_hook_active) so an unfixable failure
# can't loop forever. Per-file Ruff and MyPy run after each edit (py-file-checks.sh).

input=$(cat)
root="${CLAUDE_PROJECT_DIR:-$(cd "$(dirname "$0")/../.." && pwd)}"
cd "$root/backend" || exit 0

# Changed = uncommitted (tracked or untracked) or committed on this branch but not on main.
base=$(git merge-base HEAD origin/main 2>/dev/null || git merge-base HEAD main 2>/dev/null)
if [ -z "$(git status --porcelain -- . 2>/dev/null)" ] &&
   { [ -z "$base" ] || git diff --quiet "$base" HEAD -- . 2>/dev/null; }; then
  exit 0
fi

out=$(mktemp)
trap 'rm -f "$out"' EXIT
failed=0

run() {
  local name=$1; shift
  if ! "$@" >>"$out" 2>&1; then
    echo "--- $name failed (command: $*) ---" >>"$out"
    failed=1
  fi
}

run "ruff check" uv run --quiet ruff check .
run "ruff format" uv run --quiet ruff format --check .
run "mypy" uv run --quiet mypy .

# Pytest exit code 5 means "no tests collected", which is not a failure.
uv run --quiet pytest -q >>"$out" 2>&1
rc=$?
if [ "$rc" -ne 0 ] && [ "$rc" -ne 5 ]; then
  echo "--- pytest failed (exit $rc) ---" >>"$out"
  failed=1
fi

if [ "$failed" -eq 0 ]; then
  exit 0
fi

if printf '%s' "$input" | grep -q '"stop_hook_active": *true'; then
  echo "Backend checks still failing after a fix attempt; stopping anyway." >&2
  tail -n 60 "$out" >&2
  exit 0
fi

{
  echo "Backend checks failed (Ruff, MyPy, Pytest in backend/). Fix these before finishing:"
  tail -n 120 "$out"
} >&2
exit 2
