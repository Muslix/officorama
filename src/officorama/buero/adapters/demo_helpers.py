"""Wer in der Vorführung für jemanden arbeitet: Aufträge an Codex und Unteragenten."""

from collections.abc import Callable
from datetime import datetime, timedelta

from officorama.buero.adapters.demo_script import Script, ScriptHelper, ScriptLimit, ScriptOffice
from officorama.buero.domain.helpers import CodexUse, Helper, HelperKind, Helpers
from officorama.buero.domain.readings import Limit, Limits
from officorama.codex.domain.entries import Tokens
from officorama.shared.language import sentence
from officorama.sitzungen.domain.helper import Does, Stage

_THINKS = (Does.THINKS, sentence("doing.thinks"))


def demo_helpers(script: Script, time: Callable[[float], datetime], elapsed: float) -> Helpers:
    second = elapsed % script.duration
    begin = elapsed - second
    helpers: list[Helper] = []
    codex: dict[str, CodexUse] = {}
    for office in script.offices:
        there = [each for each in office.helpers if each.since <= second]
        helpers += (_helper(office, each, second, lambda at: time(begin + at)) for each in there)
        jobs = [each for each in there if each.kind is HelperKind.CODEX]
        if jobs:
            used = sum((_tokens(each, second) for each in jobs), Tokens())
            codex[office.id] = CodexUse(len(jobs), used)
    return Helpers(tuple(helpers), codex, _limits(script, time(begin), time(elapsed)))


def _helper(
    office: ScriptOffice, script: ScriptHelper, second: float, time: Callable[[float], datetime]
) -> Helper:
    works = second < script.until
    steps = [step for step in script.steps if step.second <= second]
    does, words = (steps[-1].does, steps[-1].sentence.spoken()) if steps else _THINKS
    is_codex = script.kind is HelperKind.CODEX
    folder = office.people[script.who].worktree if script.who else None
    return Helper(
        id=script.id,
        kind=script.kind,
        office=office.id,
        session=f"{office.id}-{script.who}" if script.who else None,
        name=script.name,
        title=script.title,
        task=" ".join(filter(None, (script.title, script.details))),
        stage=Stage.WORKING if works else script.ends,
        does=does if works else Does.NOTHING,
        sentence=words if works else "",
        since=time(script.since),
        ended=None if works else time(script.until),
        # Codex zählt alles zusammen, bei einem Unteragenten ist es die letzte Antwort.
        tokens=_tokens(script, second).total if is_codex else script.prompt + script.output,
        model=script.model,
        effort=script.effort,
        folder=f"{office.folder}\\.claude\\worktrees\\{folder}" if folder else office.folder,
        result="" if works else script.result,
    )


def _tokens(script: ScriptHelper, second: float) -> Tokens:
    done = min(1.0, (second - script.since) / (script.until - script.since))
    return Tokens(*(int(each * done) for each in (script.prompt, script.cached, script.output)))


def _limits(script: Script, begin: datetime, now: datetime) -> Limits:
    hours = (now - begin) / timedelta(hours=1)

    def limit(row: ScriptLimit) -> Limit:
        """Ein Tempo sagt Codex nicht."""
        resets_at = begin + timedelta(hours=row.resets_in_hours)
        return Limit(row.percent + row.per_hour * hours, resets_at)

    limits = script.codex_limits
    return Limits(limit(limits.week), limit(limits.five_hours), now)
