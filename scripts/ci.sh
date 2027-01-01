#!/usr/bin/env bash
# Einzige Prüfquelle: lokal, im Worktree und in GitHub Actions gleich.
#   scripts/ci.sh pruefungen   Formatierung, Linter, Typen, Architektur, Browser-Code, nichts Privates
#   scripts/ci.sh tests        pytest mit 100 % Abdeckung, Tests des Browser-Codes (node --test)
#   scripts/ci.sh windows      nur auf Windows: alle Tests samt echter Messung; nach jedem Merge auf dem PC (ADR 0001)
#   scripts/ci.sh abnahme      Playwright gegen die laufende App
#   scripts/ci.sh gate <ergebnis>...   Tor-Job der CI
# Mehrere Schritte in einem Aufruf sind erlaubt. Ohne Angabe: pruefungen tests abnahme.
# WORKERS sagt, wie viele Tests zugleich laufen, ohne Angabe vier: Im Worktree arbeiten daneben noch andere.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
export WORKERS="${WORKERS:-4}"
step() { printf '\n==> %s\n' "$*"; }

if [ "${1:-}" = gate ]; then
  shift
  [ "$#" -gt 0 ] || { echo "gate: keine Ergebnisse übergeben" >&2; exit 1; }
  for result in "$@"; do
    [ "$result" = success ] || { echo "gate: ${result} (rot)" >&2; exit 1; }
  done
  echo "gate: grün"
  exit 0
fi

pruefungen() {
  step "Formatierung"; uv run --locked ruff format --check .
  step "Linter"; uv run --locked ruff check .
  step "Typen"; uv run --locked pyright
  step "Architektur"; uv run --locked lint-imports
  step "Texte auf Deutsch und Englisch"; uv run --locked python scripts/check_texts.py
  step "Der alte Name nur in der Brücke"; uv run --locked python scripts/check_name.py
  step "Nichts Privates"; uv run --locked python scripts/check_private.py
  # Regeln für Agenten sind Sache dessen, der sie einsetzt, und liegen nicht hier (ADR 0078).
  if [ -n "$(git ls-files CLAUDE.md CLAUDE.local.md AGENTS.md .claude)" ]; then
    echo "CLAUDE.md, AGENTS.md und .claude gehören nicht in dieses Repo (ADR 0078)" >&2; exit 1
  fi
  step "Browser-Code: Syntax"
  while IFS= read -r file; do node --check "$file"; done < <(git ls-files -co --exclude-standard '*.js' '*.mjs')
  step "Nichts aus dem Netz laden"
  if grep -rnE '(src|href|url\(|import)[^#]{0,12}https?://' src/officorama/buero/adapters/static; then
    echo "Schrift, Skript oder Bild von außen: gehört ins Repo (ADR 0002)" >&2; exit 1
  fi
}

tests() {
  step "Tests"; uv run --locked pytest --quiet -m "not windows" --ignore=tests/acceptance --numprocesses "$WORKERS" --cov --cov-report=term-missing:skip-covered
  if [ -n "$(find tests -name '*.test.mjs')" ]; then
    step "Tests des Browser-Codes"; node --test --test-timeout=30000 'tests/browser/*.test.mjs'
  fi
}

# Der Ordnerdialog läuft für sich, ohne `faulthandler`: Schließt er, wirft Windows ab und zu eine Ausnahme und fängt sie
# selbst. `faulthandler` läse dabei die Aufrufe aller Threads, während sie weiterlaufen, und stürzte manchmal ab (Code 139).
windows() {
  local dialog=tests/windows/test_windows_folder_dialog.py
  step "Tests auf Windows"; uv run --locked pytest --quiet --ignore=tests/acceptance --ignore=tests/windows --numprocesses "$WORKERS"
  # Die echte Messung läuft allein, sonst misst sie die anderen Tests mit.
  step "Echte Messung"; uv run --locked pytest --quiet tests/windows --ignore="$dialog"
  step "Ordnerdialog von Windows"; uv run --locked pytest --quiet -p no:faulthandler "$dialog"
}

abnahme() { step "Abnahme"; bash scripts/acceptance.sh; }

[ "$#" -gt 0 ] || set -- pruefungen tests abnahme
for mode in "$@"; do
  case "$mode" in
    pruefungen | tests | windows | abnahme) "$mode" ;;
    *) echo "Unbekannter Schritt: $mode" >&2; exit 2 ;;
  esac
done
