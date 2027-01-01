"""Die Ansicht „Diagnose“ als JSON (docs/spec.md, Abschnitt 5)."""

from datetime import datetime

from officorama.buero.adapters.wire_board import Json
from officorama.buero.application.diagnosing import Diagnosis
from officorama.diagnose.domain.trouble import Crash, Fault
from officorama.shared.language import Say, in_words
from officorama.sitzungen.domain.fit import TESTED


def diagnosis_as_json(seen: Diagnosis, say: Say) -> Json:
    return {
        "zeit": _time(seen.at),
        "fassung": seen.own_version,
        "claude": {
            "version": seen.fit.version,
            "geprueft": TESTED,
            "neuer": seen.fit.newer,
            "nachgesehen": seen.fit.newer and seen.fit.looked,
            "befunde": [
                {"teil": finding.part.value, "text": say(finding.what)}
                for finding in seen.fit.findings
            ],
        },
        "verbrauch": {
            "cpu": round(seen.use.cpu, 1),
            "ram_mb": seen.use.ram_mb,
            "seit": _time(seen.use.since),
        },
        "absturz": _crash(seen.crash) if seen.crash else None,
        "quellen": [
            {
                "name": each.status.name,
                "ok": each.status.ok,
                "hinweis": in_words(each.status.hint, say) if each.status.hint else None,
                "gelesen": _time(each.read) if each.read else None,
                "dauer_ms": None if each.seconds is None else round(each.seconds * 1000),
            }
            for each in seen.pulses
        ],
        "fehler": [
            {
                "text": say(trouble.said),
                "zuletzt": _time(trouble.last),
                "anzahl": trouble.count,
                **_fault(trouble.fault),
            }
            for trouble in seen.troubles
        ],
    }


def _crash(crash: Crash) -> Json:
    at = _time(crash.at) if crash.at else None
    return {"begonnen": _time(crash.began), "zeit": at, **_fault(crash.fault)}


def _fault(fault: Fault) -> Json:
    """Die Stelle, an der es geschah, steht zuerst."""
    return {"art": fault.kind, "stellen": list(reversed(fault.places))}


def _time(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")
