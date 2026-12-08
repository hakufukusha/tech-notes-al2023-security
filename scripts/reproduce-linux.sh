#!/usr/bin/env bash
set -euo pipefail
# Run on a local Linux Docker engine. This creates a new disposable container.
[[ "$(uname -s)" == Linux ]] || { echo 'Use a Linux host or a dedicated Linux VM.' >&2; exit 2; }
[[ -z "${DOCKER_HOST:-}" ]] || { echo 'Unset DOCKER_HOST; remote engines are not allowed.' >&2; exit 2; }
tn_endpoint=$(docker context inspect --format '{{.Endpoints.docker.Host}}')
[[ "$tn_endpoint" == unix://* ]] || { echo 'Only a local Unix socket is allowed.' >&2; exit 2; }
tn_scripts=$(cd "$(dirname "$0")" && pwd)
tn_output=${1:-"$PWD/al2023-results-$(date -u +%Y%m%dT%H%M%SZ)"}
[[ ! -e "$tn_output" ]] || { echo 'Output directory already exists.' >&2; exit 2; }
mkdir -p "$tn_output/results"
tn_container="tech-notes-al23-$(date -u +%Y%m%dT%H%M%SZ)-$$"
tn_image='public.ecr.aws/amazonlinux/amazonlinux@sha256:5c38fd85b00ce8c094315d9b71f671f880052314a22bd25f1a027821bf61d9d7'
tn_created=0
tn_finish() {
  tn_status=$?
  trap - EXIT
  if [[ "$tn_created" == 1 ]]; then
    docker cp "$tn_container:/lab/evidence" "$tn_output/results/" || true
    docker stop "$tn_container" > "$tn_output/container-stop.log" || true
  fi
  exit "$tn_status"
}
trap tn_finish EXIT
docker run -d --platform linux/amd64 --name "$tn_container" --cpus=2 --memory=2g --pids-limit=256 \
  -e TECH_NOTES_DISPOSABLE_LAB=20261204 "$tn_image" sleep infinity > "$tn_output/container-id.txt"
tn_created=1
docker inspect "$tn_container" > "$tn_output/container-inspect.json"
sha256sum "$tn_scripts/experiment.py" "$tn_scripts/node-probe.cjs" "$tn_scripts/openssl-probe.py" > "$tn_output/executed-code-sha256.txt"
docker exec "$tn_container" dnf install -y --releasever=2023.12.20261120 \
  nodejs22 nodejs24 openssl python3 tomcat10 java-17-amazon-corretto-devel tar gzip xz procps-ng \
  2>&1 | tee "$tn_output/baseline-install.log"
for tn_file in experiment.py node-probe.cjs openssl-probe.py; do
  docker cp "$tn_scripts/$tn_file" "$tn_container:/tmp/$tn_file"
done
docker exec "$tn_container" python3 -u /tmp/experiment.py 2>&1 | tee "$tn_output/experiment.log"
