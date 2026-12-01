#!/usr/bin/env bash
set -euo pipefail

ROOT="${1:-/tmp/sovereign-suave}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="https://github.com/flashbots/suapp-examples.git"

if [ ! -d "$ROOT/suapp-examples/.git" ]; then
  mkdir -p "$ROOT"
  git clone --depth 1 "$REPO" "$ROOT/suapp-examples"
fi

cd "$ROOT/suapp-examples"
git submodule update --init --recursive
docker compose -f docker-compose.yaml -f "$SCRIPT_DIR/compose.override.yaml" up -d
printf 'SUAVE devnet: http://127.0.0.1:8545\nL1 devnet:    http://127.0.0.1:8555\n'
printf 'This is devnet sETH, not market revenue.\n'
