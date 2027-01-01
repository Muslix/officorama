#!/usr/bin/env bash
# Startet die Vorführung auf einem freien Port, führt tests/acceptance dagegen aus und räumt auf.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
port="$(uv run --locked python -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')"
uv run --locked officorama start --vorfuehrung --port "$port" &
app=$!
trap 'kill "$app" 2>/dev/null || true; wait "$app" 2>/dev/null || true' EXIT
for _ in $(seq 60); do
  curl -fsS "http://127.0.0.1:${port}/health" >/dev/null 2>&1 && break
  sleep 0.5
done
# Mehrere Browser zugleich (WORKERS, siehe ci.sh): Nacheinander brauchten 190 Tests 15 Minuten.
# Bleibt ein Test stehen, zeigt `faulthandler_timeout` nach zwei Minuten, wo: Sonst bricht der Job ab, ohne ihn zu nennen.
uv run --locked pytest --quiet tests/acceptance --numprocesses "${WORKERS:-4}" --dist worksteal -o faulthandler_timeout=120 --base-url "http://127.0.0.1:${port}"
