#!/usr/bin/env bash
# Starttest für lokal gebaute Images (in docker-image.yml und dependency-release.yml):
# scripts/smoke_test.sh <image>
set -euo pipefail

NAME="smoke-$$"
cleanup() { docker rm -f "$NAME" >/dev/null 2>&1 || true; }
trap cleanup EXIT

# wait_for <url>: wartet, bis die Anwendung im Container antwortet
wait_for() {
  for _ in $(seq 1 30); do
    if docker exec "$NAME" python3 -c "import urllib.request; urllib.request.urlopen('$1', timeout=4)" 2>/dev/null; then
      return 0
    fi
    sleep 2
  done
  echo "✗ Starttest fehlgeschlagen: $1 antwortet nicht"
  docker logs "$NAME" || true
  return 1
}

docker run -d --name "$NAME" --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges:true \
  -e ADGUARD_URL=http://127.0.0.1:1 -e ADGUARD_USER=smoke -e ADGUARD_PASSWORD=smoke "${1:?Image fehlt}" >/dev/null
wait_for http://127.0.0.1:5000/healthz
echo "✓ Starttest bestanden"
