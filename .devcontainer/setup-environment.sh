#!/usr/bin/env bash
set -euo pipefail

# Default: install the light Pixi environment (literature, knowledge, prose checks, hooks).
# Full environment (estimation, R, Quarto, TeX, kernels): bash .devcontainer/setup-environment.sh --full
mode="${1:-}"
if [[ -n "$mode" && "$mode" != --full ]]; then
  echo 'Usage: setup-environment.sh [--full]' >&2
  exit 2
fi

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
project_root="$PWD"

# Trust the workspace while preserving the user's existing trust entries.
if ! git config --global --get-all safe.directory | grep -Fx -- "$project_root" >/dev/null; then
  git config --global --add safe.directory "$project_root"
fi

# Initialize mounted-volume ownership once; later Make and kernel operations run as the user.
sudo mkdir -p .pixi data .resources /home/vscode/.cache/R /home/vscode/.cache/rattler /home/vscode/.cache/rv
sudo chown vscode:vscode /home/vscode/.cache .pixi data .resources /home/vscode/.cache/R /home/vscode/.cache/rattler /home/vscode/.cache/rv
sudo chmod u+rwX /home/vscode/.cache .pixi data .resources /home/vscode/.cache/R /home/vscode/.cache/rattler /home/vscode/.cache/rv

if [[ "$mode" == --full ]]; then
  pixi_env=default
  make sync
else
  pixi_env=light
  pixi install --locked -e light
fi

# Install project lifecycle hooks for Codex. MCP servers follow the defaults of
# scripts/setup_ide_mcp.sh (enabled by their environment variables).
PATH="$PWD/.pixi/envs/$pixi_env/bin:$PATH" bash scripts/setup_ide_mcp.sh --write --client codex --codex-hooks

if [[ "$mode" == --full ]]; then
  # Pixi supplies the R infrastructure; sync rv when research packages are requested.
  if [ "${INSTALL_R_PACKAGES:-0}" = "1" ]; then
    make r-install
  fi
fi

# Register kernels whenever the full environment exists, after any R installation.
if [ -x .pixi/envs/default/bin/python ]; then
  bash .devcontainer/register-kernels.sh
fi
