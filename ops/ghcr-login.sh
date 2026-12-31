#!/usr/bin/env bash
set -euo pipefail
export DIGITALOCEAN_ACCESS_TOKEN="$(cat /etc/orbit/do-token)"
get() { doctl secrets get orbit-staging-deploy --region tor1 --key "$1" --raw </dev/null; }
get GHCR_TOKEN | docker login ghcr.io -u "$(get GHCR_USER)" --password-stdin