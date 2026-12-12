#!/usr/bin/env bash
# Build every Python environment in the repo, each in its own folder's .venv:
#   - each git submodule that is a Python project (has a pyproject.toml): `uv sync` with all its extras
#   - each experiments/<name>/: `uv sync --locked`, from its own uv.lock
# Nothing is shared between folders. Safe to re-run.
#
#   scripts/setup.sh                  # everything
#   PYTHON=3.11 scripts/setup.sh      # submodules on another Python (default 3.10)
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
python="${PYTHON:-3.10}"
cd "$root"

git submodule update --init --recursive

# Submodules: they belong upstream, so nothing here may show up as a change in them. Their uv.lock and
# .venv are covered by their own .gitignore when it has them; anything uv writes that it doesn't
# (.python-version, ...) goes in the clone's local exclude file, never in a tracked file.
git submodule foreach --quiet 'echo "$sm_path"' | while read -r sm; do
  if [ ! -f "$sm/pyproject.toml" ]; then
    echo "== $sm: not a Python project, skipped"
    continue
  fi
  echo "== $sm (submodule)"
  (
    cd "$sm"
    exclude="$(git rev-parse --path-format=absolute --git-path info/exclude)"
    mkdir -p "$(dirname "$exclude")"
    for f in .venv/ uv.lock .python-version; do
      grep -qxF "$f" "$exclude" 2>/dev/null || echo "$f" >> "$exclude"
    done
    [ -f .python-version ] || uv python pin -q "$python"
    uv sync --all-extras
  )
  [ -z "$(git -C "$sm" status --porcelain)" ] || echo "   note: $sm has changes: git -C $sm status"
done

for p in experiments/*/pyproject.toml; do
  [ -e "$p" ] || continue
  d="$(dirname "$p")"
  echo "== $d"
  (cd "$d" && uv sync --locked)
done
echo "done"
