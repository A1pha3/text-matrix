#!/bin/sh
set -eu

site_dir="${1:-public}"
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
workspace_python="$repo_root/.conda/bin/python"

# Build into an empty directory. Pagefind retains stale fragments on incremental builds.
output=$(mktemp -d)
trap 'rm -rf "$output"' EXIT

if [ -n "${PAGEFIND_BIN:-}" ]; then
  set -- "$PAGEFIND_BIN"
elif [ -x "$workspace_python" ] && "$workspace_python" -c 'import pagefind' >/dev/null 2>&1; then
  set -- "$workspace_python" -m pagefind
elif python3 -c 'import pagefind' >/dev/null 2>&1; then
  set -- python3 -m pagefind
elif command -v npx >/dev/null 2>&1; then
  set -- npx -y pagefind
else
  echo "Pagefind runner is unavailable. Install pagefind[extended] or npx." >&2
  exit 1
fi

"$@" --site "$site_dir" --output-path "$output"
python3 "$script_dir/build_search_catalog.py" "$output"
mkdir -p "$site_dir/pagefind"
cp -R "$output/." "$site_dir/pagefind/"
