#!/usr/bin/env bash
# PostToolUse hook: after every Edit/Write/MultiEdit of a backend Python file,
# run Ruff (lint + format check) and MyPy on that file.
# Exit 2 sends the errors back to Claude so it fixes them right away.
# Pytest runs in the Stop hook (backend-checks.sh), since it's too slow per edit.

input=$(cat)
root="${CLAUDE_PROJECT_DIR:-$(cd "$(dirname "$0")/../.." && pwd)}"

file=$(printf '%s' "$input" | python3 -c '
import json, sys
try:
    data = json.load(sys.stdin)
except ValueError:
    sys.exit(0)
print((data.get("tool_input") or {}).get("file_path", ""))
')

case "$file" in
  "$root"/backend/*.py) ;;
  *) exit 0 ;;
esac
[ -f "$file" ] || exit 0
case "$file" in
  */migrations/*) exit 0 ;;
esac

cd "$root/backend" || exit 0
rel=${file#"$root/backend/"}

out=$(
  {
    uv run --quiet ruff check "$rel" || echo "--- ruff check failed ---"
    uv run --quiet ruff format --check "$rel" || echo "--- ruff format: run 'uv run ruff format $rel' ---"
    uv run --quiet mypy "$rel" || echo "--- mypy failed ---"
  } 2>&1
)

if printf '%s' "$out" | grep -q -- '^--- '; then
  {
    echo "Checks failed for backend/$rel. Fix these before moving on:"
    printf '%s\n' "$out" | head -n 80
  } >&2
  exit 2
fi
exit 0
