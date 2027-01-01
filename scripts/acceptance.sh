#!/usr/bin/env bash
# Startet die Vorführung auf einem freien Port, führt tests/acceptance dagegen aus und räumt auf.
# TEIL=2/4 nimmt nur jede vierte Datei, ab der zweiten: So teilen sich in der CI vier Rechner die Arbeit.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
part="${TEIL:-1/1}"
# Die großen zuerst reihum, dann dauern alle Teile etwa gleich lang.
mapfile -t files < <(ls -S tests/acceptance/test_*.py | awk -v part="${part%/*}" -v of="${part#*/}" 'NR % of == part % of')
[ "${#files[@]}" -gt 0 ] || { echo "TEIL=${part}: keine Tests" >&2; exit 1; }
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
uv run --locked pytest --quiet "${files[@]}" --numprocesses "${WORKERS:-4}" --dist worksteal -o faulthandler_timeout=120 --base-url "http://127.0.0.1:${port}"
