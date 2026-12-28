#!/usr/bin/env sh
set -eu

command -v docker >/dev/null 2>&1 || {
  echo "Docker and the Compose plugin are required." >&2
  exit 1
}
docker compose up --build
