"""Die Git-Ansicht als JSON, genau im Aufbau von docs/spec.md, Abschnitt 5."""

from officorama.buero.adapters.wire_board import Json
from officorama.buero.domain.branches import BranchRow, CommitRow, GitView, Maker
from officorama.buero.domain.catching_up import need_of
from officorama.git.domain.branches import BranchState, CommitContent, FileChange, Trial
from officorama.git.domain.repository import Commit, Worktree
from officorama.mediathek.domain.media import SVG, Kind, kind_of, media_type
from officorama.shared.texts import mended

MOST_FILES = 20
"""So viele Dateien mit Konflikt nennt die Ansicht je Branch."""


def git_as_json(view: GitView) -> Json:
    folder = view.main_folder
    return {
        "haupt": _state(view.main) if view.main else None,
        "nicht_committet": folder.changed if folder else 0,
        "branches": [_branch(row, view.after) for row in view.rows],
        "commits": [_logged(row) for row in view.commits],
        "mehr": view.more,
    }


def commit_as_json(content: CommitContent, maker: Maker) -> Json:
    commit = content.logged.commit
    return {
        **_commit(commit),
        **_maker(maker),
        "eltern": list(content.logged.parents),
        "text": mended(content.text),
        "dateien": [
            {
                "pfad": mended(each.path),
                "dazu": each.added,
                "weg": each.removed,
                "bild": each.added is None and picture_type(each.path) is not None,
            }
            for each in content.files
        ],
    }


def change_as_json(change: FileChange) -> Json:
    return {"text": mended(change.text), "gekuerzt": change.cut}


def picture_type(path: str) -> str | None:
    """Als was der Browser das Bild bekommt. SVG ist Text und kann Skripte enthalten."""
    kind = media_type(path) if kind_of(path) is Kind.IMAGE else None
    return None if kind == SVG else kind


def _branch(row: BranchRow, after: int) -> Json:
    branch, need = row.state.branch, need_of(row, after)
    return {
        **_state(row.state),
        **_maker(row.maker),
        "stand": row.standing.value,
        "da": row.present,
        "uebernommen": branch.taken.value if branch.taken else None,
        "worktree": _worktree(branch.worktree, row.place, lost=branch.lost),
        "nicht_committet": row.place.changed if row.place else 0,
        "zusammenfuehren": _trial(row.state.trial) if row.state.trial else None,
        "karte": row.card,
        "aufholen": need.value if need else None,
    }


def _state(state: BranchState) -> Json:
    return {
        "name": state.branch.name,
        "letzter": _commit(state.last),
        "vor": state.ahead,
        "hinter": state.behind,
        "ungepusht": state.unpushed,
        "hinter_origin": state.behind_remote,
    }


def _worktree(folder: str | None, place: Worktree | None, *, lost: bool) -> Json | None:
    if folder is None:
        return None
    return {
        "name": Worktree(folder).name,
        "hauptordner": place is not None and place.main,
        "fehlt": lost,
    }


def _trial(trial: Trial) -> Json:
    return {
        "stand": trial.outcome.value,
        "dateien": [mended(path) for path in trial.conflicts[:MOST_FILES]],
        "weitere": max(0, len(trial.conflicts) - MOST_FILES),
    }


def _logged(row: CommitRow) -> Json:
    return {
        **_commit(row.logged.commit),
        **_maker(row.maker),
        "eltern": list(row.logged.parents),
        "karte": row.card,
        "spitzen": list(row.tips),
    }


def _commit(commit: Commit) -> Json:
    return {
        "id": commit.id,
        "titel": mended(commit.title),
        "zeit": commit.at.isoformat(timespec="seconds"),
    }


def _maker(maker: Maker) -> Json:
    """`wer` ist `null`, wenn es niemandem eindeutig gehört."""
    return {"person": maker.person.id if maker.person else None, "wer": maker.name}
