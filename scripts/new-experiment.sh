#!/usr/bin/env bash
# Create an isolated uv project under experiments/<name>: its own pyproject.toml, uv.lock,
# .python-version and .venv. The cell API comes from the submodule as an editable path
# dependency, so a change in the submodule shows up in every experiment without reinstalling.
#
#   scripts/new-experiment.sh <name> [python-version]     (python defaults to 3.10)
set -euo pipefail

name="${1:?usage: scripts/new-experiment.sh <name> [python-version]}"
python="${2:-3.10}"
root="$(cd "$(dirname "$0")/.." && pwd)"
dir="$root/experiments/$name"

[[ "$name" =~ ^[a-z0-9][a-z0-9._-]*$ ]] || { echo "name: lowercase letters, digits, . _ - only" >&2; exit 1; }
[ -e "$dir" ] && { echo "$dir already exists" >&2; exit 1; }
[ -f "$root/Hackathon-NvidiaxForgis-CellsAPI/pyproject.toml" ] || {
  echo "the cell API submodule is empty: run  git submodule update --init" >&2; exit 1; }

uv init --app --no-workspace --vcs none --no-readme --python "$python" --name "$name" "$dir"
cd "$dir"
uv add --editable "../../Hackathon-NvidiaxForgis-CellsAPI[images]"

cat > main.py <<'PY'
"""Connects to the cell and prints what it has. Moves nothing."""
import os

from cell_api import Cell

cell = Cell(os.environ.get("CELL_HOST", "192.168.252.29"), os.environ["CELL_TOKEN"])
caps = cell.capabilities()
print(caps["robot"], caps["joint_names"])
print(cell.state()["mode"])
PY

echo
echo "experiments/$name ready ($(.venv/bin/python --version)). Run it with:"
echo "  cd experiments/$name && CELL_TOKEN=<team token> uv run main.py"
