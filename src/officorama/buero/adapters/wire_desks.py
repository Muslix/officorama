"""Pull Requests und Prüfungen als JSON, genau im Aufbau von docs/spec.md, Abschnitt 5."""

from datetime import datetime

from officorama.buero.adapters.wire_board import Json
from officorama.buero.application.connecting import DeskView
from officorama.buero.domain.readings import Person
from officorama.git.domain.remote import Remote
from officorama.git.domain.requests import Checks, Desk, PullRequest, Run
from officorama.shared.language import Say, in_words


def desk_as_json(view: DeskView, say: Say) -> Json:
    seen = view.seen
    return {
        "dienst": _remote(view.remote) if view.remote else None,
        "verbunden": view.connected,
        "bisher": view.before,
        "token": view.has_token,
        "gelesen": _time(seen.at) if seen.at else None,
        "problem": in_words(seen.trouble, say) if seen.trouble else None,
        "anmelden": seen.signed_out,
        "stand": _desk(seen.desk, view.people) if seen.desk else None,
    }


def _remote(remote: Remote) -> Json:
    return {
        "art": remote.service.value,
        "server": remote.server,
        "projekt": f"{remote.owner}/{remote.name}",
        "fest": remote.certain,
        "verschluesselt": remote.encrypted,
        "seite": remote.page,
    }


def _desk(desk: Desk, people: tuple[Person | None, ...]) -> Json:
    waiting = {each.number for each in desk.waiting}
    return {
        "offen": desk.open,
        "je": desk.ever,
        "hauptbranch": desk.branch,
        "pull_requests": [
            _request(each, person, each.number in waiting)
            for each, person in zip(desk.requests, people, strict=True)
        ],
        "laeufe": [_run(each) for each in desk.runs],
    }


def _request(request: PullRequest, person: Person | None, waiting: bool) -> Json:
    return {
        "nummer": request.number,
        "titel": request.title,
        "branch": request.branch,
        "person": person.id if person else None,
        "von": request.author,
        "seit": _time(request.created),
        "entwurf": request.draft,
        "pruefungen": _checks(request.checks),
        "konflikt": request.conflict,
        "freigabe": request.approval.value if request.approval else None,
        "wartet_auf_dich": waiting,
        "seite": request.address,
    }


def _run(run: Run) -> Json:
    return {
        "commit": run.commit,
        "satz": run.title,
        "zeit": _time(run.at),
        "pruefungen": _checks(run.checks),
        "seite": run.address,
    }


def _checks(checks: Checks) -> Json:
    return {"stand": checks.state.value if checks.state else None, "rot": list(checks.failed)}


def _time(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")
