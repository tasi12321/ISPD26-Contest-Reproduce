#!/bin/bash
# Run a command inside the contest image with this repo mounted at the same
# path as on the host, as the calling user (so output files are not root-owned).
#   repro/docker.sh repro/run_flow.sh baseline aes_cipher_top results/baseline/aes_cipher_top
#   repro/docker.sh            # interactive shell
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="${ISPD26_IMAGE:-udxs/ispd26:v4}"
tty=(); [ -t 0 ] && tty=(-it)
[ $# -gt 0 ] || set -- bash
exec docker run --rm "${tty[@]}" --init \
  --user "$(id -u):$(id -g)" -e HOME=/tmp \
  -v "$REPO:$REPO" -w "$PWD" \
  --entrypoint "" "$IMAGE" "$@"
