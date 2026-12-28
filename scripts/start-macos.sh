#!/usr/bin/env sh
set -eu

command -v docker >/dev/null 2>&1 || {
  echo "Docker is required. Install Docker Desktop for Mac and start it first." >&2
  exit 1
}
docker compose up --build
