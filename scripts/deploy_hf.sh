#!/usr/bin/env bash
# Deploy the committed app to a Hugging Face Docker Space.
#
#   hf auth login                                  # once, with a write token
#   scripts/deploy_hf.sh <hf-username>/vayuwise
#
# Only files committed at HEAD are uploaded (never .venv, data/ or secrets). The Space gets
# deploy/hf/README.md, whose front matter tells Hugging Face to build the Dockerfile.
set -euo pipefail

SPACE="${1:?usage: scripts/deploy_hf.sh <hf-username>/<space-name>}"
ROOT="$(git rev-parse --show-toplevel)"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

git -C "$ROOT" archive HEAD Dockerfile .dockerignore requirements.txt vayuwise models reports web \
  | tar -x -C "$STAGE"
cp "$ROOT/deploy/hf/README.md" "$STAGE/README.md"

hf repo create "$SPACE" --repo-type space --space-sdk docker --no-private --exist-ok
hf upload "$SPACE" "$STAGE" . --repo-type space --delete "*" \
  --commit-message "Deploy $(git -C "$ROOT" rev-parse --short HEAD) from GitHub main"

echo "Deployed. App URL: https://${SPACE/\//-}.hf.space (build takes a few minutes)"
