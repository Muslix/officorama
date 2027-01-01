"""Der Aufbau von `vorfuehrung/arbeitstag.json`, streng geprüft: Ein Tippfehler fällt sofort auf."""

import json
from collections.abc import Mapping
from datetime import datetime, time
from enum import StrEnum
from pathlib import Path
from typing import cast

from pydantic import BaseModel, ConfigDict, Field

from officorama.board.domain.backups import Occasion
from officorama.board.domain.card import Column, Effort, Priority
from officorama.board.domain.evidence import Lack
from officorama.board.domain.insight import Kind
from officorama.board.domain.measuring import Measure
from officorama.board.domain.observations import Way
from officorama.board.domain.recurring import Every
from officorama.board.domain.reforms import FEW
from officorama.board.domain.rule import Standing
from officorama.buero.domain.helpers import HelperKind
from officorama.buero.domain.outfits import Outfit
from officorama.buero.domain.readings import Desk, WallColour
from officorama.git.domain.repository import Taken
from officorama.git.domain.requests import Approval, CheckState
from officorama.last.domain.godot import Queue
from officorama.shared.language import Language, Sentence, sentence
from officorama.sitzungen.domain.helper import Does
from officorama.sitzungen.domain.helper import Stage as HelperStage
from officorama.sitzungen.domain.talk import PartKind
from officorama.steuerung.domain.models import PRESET
from officorama.team.domain.team import SpeechKind


class What(StrEnum):
    """Was in einer Sekunde geschieht. Die Tätigkeiten heißen wie im Stand."""

    ARRIVES = "kommt"
    LEAVES = "geht"
    READS = "liest"
    WRITES = "schreibt"
    TESTS = "testet"
    RENDERS = "rendert"
    THINKS = "denkt"
    COMPACTS = "fasst_zusammen"
    ASKS = "fragt"
    NEEDS_APPROVAL = "braucht_freigabe"
    STAYS_SILENT = "meldet_sich_nicht"
    """Der Nutzer hat sie im Hintergrund gestartet, und Claude Code fragt erst etwas."""
    CLICKS_INTO = "markiert"
    """Der Nutzer hat in ihr Terminal geklickt. Darin ist jetzt etwas markiert, und sie steht still,
    bis sie nach dem Drehbuch etwas tut oder er die Markierung aufhebt."""
    HOLDS = "hold"
    RESTS = "frei"
    WRITES_TO = "nachricht"
    BLENDER_STARTS = "blender_startet"
    BLENDER_ENDS = "blender_endet"
    CODEX_STARTS = "codex_startet"
    CODEX_ENDS = "codex_endet"
    FINISHES = "fertig"
    COMMITS = "commit"
    PUSHES = "push"
    MEETING_BEGINS = "meeting_beginnt"


class _Entry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ScriptOption(_Entry):
    label: str = Field(alias="name")
    description: str = Field(alias="erklaerung", default="")


class ScriptInquiryQuestion(_Entry):
    text: str = Field(alias="frage")
    options: tuple[ScriptOption, ...] = Field(alias="antworten")
    multiple: bool = Field(alias="mehrere", default=False)


class Step(_Entry):
    second: int = Field(alias="sekunde")
    what: What = Field(alias="was")
    who: str = Field(alias="wer", default="")
    to: str = Field(alias="an", default="")
    sentence: str = Field(alias="satz", default="")
    questions: tuple[ScriptInquiryQuestion, ...] = Field(alias="fragen", default=())
    """Bei `fragt`: Das lässt sich im Büro beantworten, wenn die Person steuerbar ist."""
    task: str = Field(alias="aufgabe", default="")
    docs: tuple[str, ...] = ()
    """Was sich dabei unter `docs` ändert."""
    handover: str = Field(alias="uebergabe", default="")
    """Was sie in diesem Augenblick als Übergabe ans Board schreibt."""
    tidies: bool = Field(alias="raeumt_weg", default=False)
    """Dabei löscht sie Dateien oder räumt Branches weg."""


class ScriptSpent(_Entry):
    """Wie viele Antworten jemand bekam, bevor die Vorführung beginnt."""

    today: int = Field(alias="heute", default=0)
    week: int = Field(alias="sechs_tage", default=0)
    """An den sechs Tagen davor."""
    review: int = Field(alias="seit_rueckblick", default=0)
    """Davon seit dem letzten Rückblick."""
    reread: float = Field(alias="anteil_neu_eingelesen", default=0, ge=0, le=1)


class ScriptStartFile(_Entry):
    name: str
    tokens: int


class ScriptStart(_Entry):
    """Was eine Sitzung bis zur ersten Arbeit las."""

    base: int = Field(alias="grundlast")
    read: int = Field(alias="gelesen")
    done: bool = Field(alias="fertig", default=True)
    files: tuple[ScriptStartFile, ...] = Field(alias="dateien", default=())


class ScriptChoice(_Entry):
    model: str = Field(alias="modell", default=PRESET.model)
    effort: str = Field(alias="aufwand", default=PRESET.effort)


class ScriptPerson(_Entry):
    name: str
    role: str | None = Field(alias="rolle", default=None)
    desk: Desk | None = Field(alias="tisch", default=None)
    """Ohne sitzt sie, wo ihre Rolle hingehört oder etwas frei ist."""
    title: str = Field(alias="titel")
    compactions: int = Field(alias="zusammenfassungen")
    context: int = Field(alias="kontext")
    full_at: int | None = Field(alias="voll_bei", default=None)
    steerable: bool = Field(alias="steuerbar")
    spent: ScriptSpent = Field(alias="verbrauch")
    start: ScriptStart | None = Field(alias="anfang", default=None)
    runs: ScriptChoice = Field(alias="laeuft_mit", default=ScriptChoice())
    """Womit ihre Sitzung wirklich läuft, nicht was im Büro gewählt ist."""
    worktree: str | None = None
    """Ohne arbeitet sie im Hauptordner."""
    files: tuple[str, ...] = Field(alias="dateien", default=())
    """Was sie dort außer ihren Dokumenten ändert."""


class ScriptFormer(_Entry):
    """Eine Sitzung, die heute nicht mehr da ist. Ohne Namen weiß niemand mehr, wer das war."""

    name: str | None = None
    role: str | None = Field(alias="rolle", default=None)
    spent: ScriptSpent = Field(alias="verbrauch")


class ScriptRole(_Entry):
    name: str
    folder: str = Field(alias="ordner")
    does: str = Field(alias="aufgabe", default="")
    """Leer: Es gilt der eingebaute Satz."""


class ScriptEarlierCommit(_Entry):
    """Von gestern, längst im Hauptbranch und gepusht."""

    hours_ago: float = Field(alias="vor_stunden")
    """Vom Beginn des Tages an gerechnet."""
    title: str = Field(alias="satz")
    docs: tuple[str, ...] = ()


class ScriptBranch(_Entry):
    """Ein alter Branch, an dem gerade niemand arbeitet. Die in den Worktrees der Personen
    entstehen aus dem Ablauf."""

    name: str
    commits: tuple[ScriptEarlierCommit, ...] = Field(min_length=1)
    """Das Neueste zuerst."""
    unrelated: bool = Field(alias="unverwandt", default=False)
    taken: Taken | None = Field(alias="uebernommen", default=None)
    merged: ScriptEarlierCommit | None = Field(alias="zusammengefuehrt", default=None)
    """Der Commit, mit dem er in den Hauptbranch kam."""
    conflicts: tuple[str, ...] = Field(alias="konflikte", default=())
    files: tuple[str, ...] = Field(alias="dateien", default=())
    """Was er im Hauptbranch ändert, wenn er dort ankommt."""
    worktree: str | None = None
    lost: bool = Field(alias="worktree_fehlt", default=False)
    unpushed: int = Field(alias="ungepusht", default=0)
    behind_remote: int | None = Field(alias="hinter_origin", default=None)


class ScriptRequest(_Entry):
    """Ein offener Pull Request, wie ihn das erfundene Forgejo zeigt."""

    number: int = Field(alias="nummer")
    title: str = Field(alias="titel")
    branch: str
    author: str = Field(alias="von")
    hours_ago: float = Field(alias="vor_stunden")
    checks: CheckState | None = Field(alias="pruefungen", default=None)
    failed: tuple[str, ...] = Field(alias="rot", default=())
    conflict: bool = Field(alias="konflikt", default=False)
    approval: Approval | None = Field(alias="freigabe", default=None)
    draft: bool = Field(alias="entwurf", default=False)
    foreign: bool = Field(alias="aus_kopie", default=False)
    asked: bool = Field(alias="fragt_dich", default=False)


class ScriptRun(_Entry):
    """Ein Commit auf dem Hauptbranch dort, mit seinen Prüfungen."""

    hours_ago: float = Field(alias="vor_stunden")
    title: str = Field(alias="satz")
    checks: CheckState | None = Field(alias="pruefungen", default=None)
    failed: tuple[str, ...] = Field(alias="rot", default=())


class ScriptForge(_Entry):
    origin: str
    requests: tuple[ScriptRequest, ...] = Field(alias="pull_requests")
    """Das Neueste zuerst, wie auch bei den Läufen."""
    runs: tuple[ScriptRun, ...] = Field(alias="laeufe")


class ScriptChange(_Entry):
    path: str = Field(alias="datei")
    hunk: str | None = Field(alias="aenderung")
    """`None`: Es ist kein Text."""
    picture: str = Field(alias="bild", default="")
    """Welche Datei unter `medien` es zeigt."""


class ScriptInsight(_Entry):
    """Was ein Commit ändert, erkannt an seiner ersten Zeile."""

    title: str = Field(alias="satz")
    text: str = ""
    """Der Rest der Nachricht."""
    changes: tuple[ScriptChange, ...] = Field(alias="dateien", min_length=1)


class ScriptNote(_Entry):
    since: int = Field(alias="ab")
    date: str = Field(alias="datum")
    author: str = Field(alias="von")
    technique: str = Field(alias="technik")
    evidence: str = Field(alias="beleg")
    audience: str = Field(alias="fuer_wen")


class ScriptSpeech(_Entry):
    role: str = Field(alias="rolle")
    kind: SpeechKind = Field(alias="art")
    text: str | None


class ScriptReview(_Entry):
    since: int = Field(alias="ab")
    held: datetime | None = Field(alias="war_am", default=None)
    """Wann er war, wenn er vor dem Beginn liegt."""
    number: int = Field(alias="nummer")
    date: str = Field(alias="datum")
    change: str = Field(alias="aenderung")
    speeches: tuple[ScriptSpeech, ...] = Field(alias="beitraege")


class ScriptCheck(_Entry):
    """Eine Zeile aus `PRUEFUNG.md`."""

    round: int = Field(alias="rueckblick")
    change: str = Field(alias="geaendert")
    measure: str = Field(alias="gemessen_an")
    before: str = Field(alias="vorher")
    after: str = Field(alias="nachher", default="")
    verdict: str = Field(alias="urteil", default="")


class ScriptTeam(_Entry):
    roles: tuple[ScriptRole, ...] = Field(alias="rollen")
    board: tuple[ScriptNote, ...] = Field(alias="brett")
    decisions: tuple[str, ...] = Field(alias="entschieden", default=())
    reviews: tuple[ScriptReview, ...] = Field(alias="rueckblicke")
    checks: tuple[ScriptCheck, ...] = Field(alias="pruefung", default=())


class ScriptComment(_Entry):
    author: str = Field(alias="von")
    """Der Schlüssel einer Person."""
    text: str


class ScriptEvidence(_Entry):
    """Was beim Abgeben am Nachweis stand."""

    proof: str = Field(alias="geprueft", default="")
    commits: tuple[str, ...] = ()
    """Ihre Titel, das Neueste zuerst."""
    files: int = Field(alias="geaendert", default=0)
    lacks: tuple[Lack, ...] = Field(alias="ohne", default=())
    reason: str = Field(alias="grund", default="")


class ScriptMeasured(_Entry):
    """Wann eine schon fertige Karte wo lag, in Stunden vor dem Beginn des Tages, und was das Büro
    an ihr gemessen hat."""

    taken: float = Field(alias="genommen")
    reopened: float | None = Field(alias="wieder_offen", default=None)
    """Dann nahm sie jemand gleich noch einmal."""
    submitted: float = Field(alias="abgegeben")
    done: float = Field(alias="fertig")
    held: int = Field(alias="angehalten", default=0)
    """Sekunden."""
    messages: int = Field(alias="nachrichten")
    read: int | None = Field(alias="gelesen", default=None)


class ScriptCard(_Entry):
    number: int = Field(alias="nr")
    title: str = Field(alias="titel")
    description: str = Field(alias="beschreibung", default="")
    done_when: str = Field(alias="fertig_wenn", default="")
    files: tuple[str, ...] = Field(alias="dateien", default=())
    needs: tuple[int, ...] = Field(alias="braucht", default=())
    only_if: dict[int, tuple[str, ...]] = Field(alias="nur_bei", default={})
    """Je Frage aus `braucht` die Antworten, die freigeben."""
    column: Column = Field(alias="spalte")
    priority: Priority = Field(alias="prioritaet", default=Priority.NORMAL)
    role: str | None = Field(alias="fuer", default=None)
    builder: str | None = Field(alias="gebaut_von", default=None)
    """Der Schlüssel der Person. Unter „In Arbeit“ hat sie die Karte noch."""
    reopened: int = Field(alias="wieder_offen", default=0)
    benefit: str = Field(alias="nutzen", default="")
    effort: Effort | None = Field(alias="aufwand", default=None)
    first_step: str = Field(alias="erster_schritt", default="")
    author: str | None = Field(alias="von", default=None)
    """Wer sie anlegte, ohne Angabe der Nutzer."""
    comments: tuple[ScriptComment, ...] = Field(alias="kommentare", default=())
    handover: str = Field(alias="uebergabe", default="")
    """Von dem, der sie hat."""
    answers: int = Field(alias="antworten", default=0)
    """So viele brauchte sie bis zum Beginn des Tages."""
    branch: str = ""
    """Darauf liegt, was zuletzt abgegeben wurde."""
    evidence: ScriptEvidence | None = Field(alias="nachweis", default=None)
    ended_hours_ago: float | None = Field(alias="abgegeben_vor_stunden", default=None)
    measured: ScriptMeasured | None = Field(alias="gemessen", default=None)


class ScriptCardQuestion(_Entry):
    number: int = Field(alias="nr")
    since: int = Field(alias="ab", default=0)
    """Kommt sie erst später, bekommt sie die nächste freie Nummer."""
    text: str = Field(alias="frage")
    background: str = Field(alias="hintergrund")
    answers: tuple[str, ...] = Field(alias="antworten")
    recommendation: str = Field(alias="empfehlung")
    author: str = Field(alias="von")
    card: int | None = Field(alias="karte", default=None)


class ScriptEarlierBoard(_Entry):
    """Wie das Board an einem Tag davor aussah, als Unterschied zum Beginn des Tages."""

    days_ago: int = Field(alias="vor_tagen")
    occasion: Occasion = Field(alias="anlass", default=Occasion.DAILY)
    without: tuple[int, ...] = Field(alias="ohne", default=())
    titles: dict[int, str] = Field(alias="titel", default_factory=dict[int, str])
    columns: dict[int, Column] = Field(alias="spalten", default_factory=dict[int, Column])


class ScriptCase(_Entry):
    text: str = Field(alias="fall")
    value: float = Field(alias="wert")
    hours_ago: float = Field(alias="vor_stunden")
    left_out: str = Field(alias="zaehlt_nicht", default="")
    """Warum nicht."""


class ScriptReform(_Entry):
    """Eine Änderung am Ablauf. Mit `mass` zählt das Board selbst, sonst zählen die `faelle`."""

    change: str = Field(alias="geaendert")
    hours_ago: float = Field(alias="vor_stunden")
    author: str = Field(alias="von")
    measure: Measure | None = Field(alias="mass", default=None)
    own: str = Field(alias="gezaehlt", default="")
    per: str = Field(alias="je", default="")
    enough: int = Field(alias="genug", default=FEW)
    before: tuple[ScriptCase, ...] = Field(alias="vorher", default=())
    after: tuple[ScriptCase, ...] = Field(alias="nachher", default=())
    hints: tuple[str, ...] = Field(alias="hinweise", default=())


class ScriptProposal(_Entry):
    change: str = Field(alias="geaendert")
    measure: Measure = Field(alias="mass")
    roles: tuple[str, ...] = Field(alias="fuer")
    sources: tuple[int, ...] = Field(alias="aus")
    """Die Nummern der Beiträge."""


class ScriptMeeting(_Entry):
    """Was der Prüfer am Ende eines Meetings einträgt."""

    summary: str = Field(alias="zusammenfassung")
    conflicts: str = Field(alias="widersprueche", default="")
    verdict: str = Field(alias="urteil")
    proposal: ScriptProposal = Field(alias="aenderung")
    """Nur, wenn sie noch niemand vorschlug."""
    answers: int = Field(alias="antworten")
    """So viele bekam der Prüfer dabei."""


class ScriptEarlierMeeting(_Entry):
    """Eines vor dem Beginn, nur mit `--nach-meetings`."""

    hours_ago: float = Field(alias="vor_stunden")
    summary: str = Field(alias="zusammenfassung")
    answers: int | None = Field(alias="antworten", default=None)
    """Fehlt es, ist der Verbrauch nicht messbar."""
    proposal: ScriptReform | None = Field(alias="aenderung", default=None)
    standing: Standing = Field(alias="stand", default=Standing.VALID)


class ScriptKnowledge(_Entry):
    number: int = Field(alias="nr")
    since: int = Field(alias="ab", default=0)
    kind: Kind = Field(alias="art")
    title: str = Field(alias="titel")
    text: str = ""
    reason: str = Field(alias="grund", default="")
    proof: str = Field(alias="beleg", default="")
    roles: tuple[str, ...] = Field(alias="fuer", default=())
    author: str | None = Field(alias="von", default=None)
    """Fehlt er, war es der Nutzer."""
    days: int = Field(alias="vor_tagen", default=0)
    unread: int = Field(alias="ungelesen_seit_tagen", default=0)
    replaces: int | None = Field(alias="ersetzt", default=None)
    on_file: bool = Field(alias="aus_datei", default=False)
    """Stand schon in den Dateien des Teams, unter demselben Titel."""
    proposed: bool = Field(alias="vorschlag", default=False)


class ScriptVoice(_Entry):
    author: str = Field(alias="von")
    text: str
    proof: str = Field(alias="beleg", default="")
    hours_ago: float = Field(alias="vor_stunden", default=0)


class ScriptObservation(_Entry):
    number: int = Field(alias="nr")
    since: int = Field(alias="ab", default=0)
    way: Way = Field(alias="art")
    text: str
    proof: str = Field(alias="beleg", default="")
    roles: tuple[str, ...] = Field(alias="fuer", default=())
    author: str = Field(alias="von")
    hours_ago: float = Field(alias="vor_stunden", default=0)
    voices: tuple[ScriptVoice, ...] = Field(alias="auch", default=())
    insight: int | None = Field(alias="wissen", default=None)
    reached: tuple[str, ...] = Field(alias="bekamen", default=())
    """Wer ihn schon hat."""
    closed: str = Field(alias="geschlossen", default="")
    """Warum die Leitung ihn schloss; leer, wenn sie es nicht tat."""


class ScriptMove(_Entry):
    """Was jemand im Lauf des Tages mit einer Karte tut."""

    since: int = Field(alias="ab")
    who: str = Field(alias="wer")
    number: int = Field(alias="nr")
    column: Column = Field(alias="spalte")
    needs: tuple[int, ...] | None = Field(alias="braucht", default=None)
    reason: str = Field(alias="grund", default="")
    evidence: ScriptEvidence | None = Field(alias="nachweis", default=None)


class ScriptGuideline(_Entry):
    """Eine Arbeitsregel des Nutzers, oder eine, die jemand vorschlägt."""

    text: str = Field(alias="regel")
    roles: tuple[str, ...] = Field(alias="fuer", default=())
    hours_ago: float = Field(alias="vor_stunden", default=0)
    since: int = Field(alias="ab", default=0)
    author: str = Field(alias="von", default="")
    """Leer: der Nutzer."""


class ScriptCommission(_Entry):
    """Ein Auftrag des Nutzers. Seine Nummer ist sein Platz in der Liste, ab 1."""

    text: str
    hours_ago: float = Field(alias="vor_stunden", default=0)
    cards: tuple[int, ...] = Field(alias="karten", default=())
    """Was die Leitung daraus machte."""
    split: str | None = Field(alias="aufgeteilt", default=None)
    """Womit sie meldete, dass alle Wünsche darin Karten sind."""


class ScriptRecurring(_Entry):
    """Eine Karte, die nach einem Zeitplan kommt."""

    title: str = Field(alias="titel")
    description: str = Field(alias="beschreibung", default="")
    role: str = Field(alias="rolle", default="")
    every: Every = Field(alias="jeden")
    day: int = Field(alias="tag", default=0)
    at: time = Field(alias="um", default=time(8))
    hours_ago: float = Field(alias="vor_stunden")
    card: int | None = Field(alias="karte", default=None)
    """Die letzte, die davon ans Board kam."""
    paused: bool = Field(alias="angehalten", default=False)


class ScriptBoard(_Entry):
    cards: tuple[ScriptCard, ...] = Field(alias="karten")
    """In jeder Spalte von oben nach unten."""
    questions: tuple[ScriptCardQuestion, ...] = Field(alias="fragen")
    insights: tuple[ScriptKnowledge, ...] = Field(alias="wissen", default=())
    observations: tuple[ScriptObservation, ...] = Field(alias="beitraege", default=())
    moves: tuple[ScriptMove, ...] = Field(alias="wege", default=())
    earlier: tuple[ScriptEarlierBoard, ...] = Field(alias="sicherungen", default=())
    reforms: tuple[ScriptReform, ...] = Field(alias="aenderungen", default=())
    guidelines: tuple[ScriptGuideline, ...] = Field(alias="regeln", default=())
    commissions: tuple[ScriptCommission, ...] = Field(alias="auftraege", default=())
    recurring: tuple[ScriptRecurring, ...] = Field(alias="wiederkehrend", default=())


class ScriptSentence(_Entry):
    """Ein Satz aus dem Katalog, wie ihn auch das Büro am echten PC sagt."""

    key: str = Field(alias="satz")
    values: dict[str, str | int | ScriptSentence] = Field(alias="werte", default_factory=dict)

    def spoken(self) -> Sentence:
        values = {
            name: value.spoken() if isinstance(value, ScriptSentence) else value
            for name, value in self.values.items()
        }
        return sentence(self.key, **values)


class ScriptAlert(_Entry):
    since: int = Field(alias="ab")
    until: int = Field(alias="bis")
    text: ScriptSentence


class ScriptOfficeAlert(ScriptAlert):
    person: str
    suggestion: ScriptSentence = Field(alias="vorschlag")


class ScriptGrown(_Entry):
    """Eine Datei, die Sitzungen beim Anfangen lesen und die zu groß geworden ist."""

    since: int = Field(alias="ab")
    until: int = Field(alias="bis")
    name: str
    kilobytes: int = Field(alias="kb")


class ScriptHandover(_Entry):
    """Eine Übergabe vom Vortag."""

    hours_ago: float = Field(alias="vor_stunden")
    """Vom Beginn des Tages an gerechnet."""
    who: str = Field(alias="wer")
    text: str = Field(alias="uebergabe")


class ScriptLeftInFile(_Entry):
    """Die Übergabe dieser Rolle steht nur in ihrer Datei, nicht am Board."""

    since: int = Field(alias="ab")
    until: int = Field(alias="bis")
    role: str = Field(alias="rolle")


class ScriptOldFiles(_Entry):
    """Die alten Dateien mit den Übergaben liegen noch da, und niemand braucht sie mehr."""

    since: int = Field(alias="ab")
    until: int = Field(alias="bis")


class ScriptOverlap(_Entry):
    """Zwei ändern in ihren Worktrees dieselben Dateien, ihr Branch heißt wie der Worktree. Oder
    zwei Branches, an denen niemand sitzt, stoßen beim Zusammenführen zusammen."""

    since: int = Field(alias="ab")
    until: int = Field(alias="bis")
    who: tuple[str, str] | None = Field(alias="wer", default=None)
    branches: tuple[str, str] = ("", "")
    """Ohne `wer`."""
    files: tuple[str, ...] = Field(alias="dateien")


class ScriptQueue(_Entry):
    since: int = Field(alias="ab")
    until: int = Field(alias="bis")
    waits_for: Queue = Field(alias="auf")


class ScriptEarlier(_Entry):
    """Eine Sitzung von früher, die der Nutzer fortsetzen kann."""

    role: str = Field(alias="rolle")
    title: str = Field(alias="titel")
    hours_ago: float = Field(alias="vor_stunden")
    model: str = Field(alias="modell", default=PRESET.model)


class ScriptTalk(_Entry):
    """Ein Teil des Gesprächs mit dem Nutzer."""

    second: int = Field(alias="sekunde")
    """Vor dem Beginn des Tages negativ."""
    kind: PartKind = Field(alias="art")
    text: str = ""
    count: int = Field(alias="anzahl", default=0)
    lasts: int = Field(alias="dauer", default=0)
    """So lange vorher begannen die Schritte."""
    final: bool = Field(alias="fertig", default=False)
    """Damit endete ihr Zug."""


class ScriptChangedRole(_Entry):
    """Hat der Nutzer im Büro geändert, steht aber noch nicht in `ABLAUF.md`."""

    role: str = Field(alias="rolle")
    name: str = Field(alias="neu")
    does: str = Field(alias="aufgabe")


class ScriptSquadMember(_Entry):
    role: str = Field(alias="rolle")
    runs: ScriptChoice | None = Field(alias="mit", default=None)
    resume: bool = Field(alias="fortsetzen", default=False)
    task: str = Field(alias="auftrag", default="")


class ScriptSquad(_Entry):
    """Ein festes Team."""

    name: str
    members: tuple[ScriptSquadMember, ...] = Field(alias="mitglieder")


class ScriptTemplate(_Entry):
    """Eine eigene Vorlage für den ersten Auftrag."""

    name: str
    role: str = Field(alias="rolle")
    runs: ScriptChoice = Field(alias="mit")
    task: str = Field(alias="auftrag")


class ScriptGear(_Entry):
    """Was die Sitzungen eines Büros laden könnten."""

    there: dict[str, tuple[str, ...]] = Field(alias="vorhanden", default_factory=dict)
    """Je Art die Namen."""
    calls: dict[str, dict[str, int]] = Field(alias="benutzt", default_factory=dict)
    """Je Person, wie oft sie welches Werkzeug aufrief; hinter einem Leerzeichen, welchen Skill oder
    Helfer."""


class ScriptBeginning(_Entry):
    """Womit eine Sitzung begann."""

    who: str = Field(alias="wer")
    hours_ago: float = Field(alias="vor_stunden")
    """Vom Beginn des Tages an gerechnet."""
    tokens: int


class ScriptHelperStep(_Entry):
    second: int = Field(alias="sekunde")
    does: Does = Field(alias="taetigkeit")
    sentence: ScriptSentence = Field(alias="satz")


class ScriptHelper(_Entry):
    """Ein Auftrag an Codex oder ein Unteragent von Claude."""

    id: str
    kind: HelperKind = Field(alias="art")
    name: str
    who: str | None = Field(alias="fuer", default=None)
    """Der Schlüssel der Person, die ihn geschickt hat; ohne weiß es niemand."""
    since: int = Field(alias="ab")
    """Vor dem Beginn des Tages negativ."""
    until: int = Field(alias="bis")
    ends: HelperStage = Field(alias="ende", default=HelperStage.DONE)
    title: str = Field(alias="auftrag")
    details: str = Field(alias="einzelheiten", default="")
    """Steht im ganzen Auftrag nach dem ersten Satz."""
    result: str = Field(alias="ergebnis", default="")
    model: str = Field(alias="modell")
    effort: str | None = Field(alias="aufwand", default=None)
    prompt: int = Field(alias="eingabe", default=0)
    """So viele Tokens sind es am Ende, mit denen aus dem Cache."""
    cached: int = Field(alias="cache_lesen", default=0)
    output: int = Field(alias="ausgabe", default=0)
    steps: tuple[ScriptHelperStep, ...] = Field(alias="ablauf", default=())
    """Vorher denkt er."""


class ScriptOffice(_Entry):
    id: str
    name: str
    folder: str = Field(alias="ordner")
    files: tuple[str, ...] = Field(alias="dateien", default=())
    """Was oben im Ordner liegt, Ordner mit `/` am Ende. Daran erkennt das Büro die Art."""
    git: bool
    check: str = Field(alias="pruefbefehl", default="")
    wall: WallColour = Field(alias="wandfarbe")
    godot_places: int = Field(alias="godot_plaetze", default=0)
    godot_queue: tuple[ScriptQueue, ...] = Field(alias="godot_schlange", default=())
    models: dict[str, ScriptChoice] = Field(alias="modelle", default_factory=dict)
    """Was der Nutzer je Rolle gewählt hat."""
    squads: tuple[ScriptSquad, ...] = Field(alias="teams", default=())
    templates: tuple[ScriptTemplate, ...] = Field(alias="vorlagen", default=())
    changed_roles: tuple[ScriptChangedRole, ...] = Field(alias="rollen_geaendert", default=())
    outfits: Mapping[str, Outfit] = Field(alias="tische", default_factory=dict[str, Outfit])
    """Was der Nutzer Rollen auf den Tisch stellte, die das Büro nicht kennt."""
    hidden_roles: tuple[str, ...] = Field(alias="rollen_ausgeblendet", default=())
    people: dict[str, ScriptPerson] = Field(alias="personen")
    talks: dict[str, tuple[ScriptTalk, ...]] = Field(alias="gespraeche", default_factory=dict)
    earlier: dict[str, ScriptEarlier] = Field(alias="fortsetzbar", default_factory=dict)
    """Das Neueste zuerst."""
    helpers: tuple[ScriptHelper, ...] = Field(alias="helfer", default=())
    former: tuple[ScriptFormer, ...] = Field(alias="fruehere", default=())
    gear: ScriptGear = Field(alias="ausstattung", default=ScriptGear())
    beginnings: tuple[ScriptBeginning, ...] = Field(alias="grundlast", default=())
    """Das Neueste zuerst."""
    team: ScriptTeam | None = None
    board: ScriptBoard | None = None
    """Wie es am Anfang aussieht. Danach ändern es der Nutzer und jedes `fertig` im Ablauf."""
    meeting: ScriptMeeting | None = None
    earlier_meetings: tuple[ScriptEarlierMeeting, ...] = Field(
        alias="fruehere_meetings", default=()
    )
    """Das älteste zuerst."""
    alerts: tuple[ScriptOfficeAlert, ...] = Field(alias="warnungen", default=())
    grown: tuple[ScriptGrown, ...] = Field(alias="zu_gross", default=())
    left_in_files: tuple[ScriptLeftInFile, ...] = Field(alias="nur_in_datei", default=())
    old_files: tuple[ScriptOldFiles, ...] = Field(alias="alte_dateien", default=())
    overlaps: tuple[ScriptOverlap, ...] = Field(alias="ueberschneidungen", default=())
    yesterday: tuple[ScriptEarlierCommit, ...] = Field(alias="gestern", default=())
    """Das Neueste zuerst."""
    handovers: tuple[ScriptHandover, ...] = Field(alias="uebergaben", default=())
    """Hängen auch am Board, wenn sonst noch nichts daran ist."""
    branches: tuple[ScriptBranch, ...] = ()
    forge: ScriptForge | None = Field(alias="forgejo", default=None)
    """Was dort läge, wenn der Nutzer das Büro damit verbindet."""
    insights: tuple[ScriptInsight, ...] = Field(alias="einblicke", default=())
    steps: tuple[Step, ...] = Field(alias="ablauf")


class ScriptLoad(_Entry):
    name: str = ""
    count: int = Field(alias="anzahl", default=1)
    cpu: float
    ram_mb: int
    gpu: float = 0
    vram_mb: int = 0


class ScriptOther(_Entry):
    """Eine Zeile, die zu keinem Büro gehört."""

    name: str
    session: str | None = Field(alias="sitzung", default=None)
    programs: tuple[ScriptLoad, ...] = Field(alias="programme")


class ScriptMachine(_Entry):
    ram_total_mb: int = Field(alias="ram_gesamt_mb")
    vram_total_mb: int = Field(alias="vram_gesamt_mb")
    claude: ScriptLoad
    godot: ScriptLoad
    blender: ScriptLoad
    codex: ScriptLoad
    helpers: ScriptLoad = Field(alias="hilfsprogramme")
    others: tuple[ScriptOther, ...] = Field(alias="andere")


class ScriptAnswer(_Entry):
    """Was eine Antwort im Schnitt kostet. Je Sekunde Arbeit gibt es eine."""

    context: int = Field(alias="kontext")
    weighted: int = Field(alias="gewichtet")
    input: int = Field(alias="eingabe")
    cache_write: int = Field(alias="cache_schreiben")
    cache_read: int = Field(alias="cache_lesen")
    output: int = Field(alias="ausgabe")


class ScriptLimit(_Entry):
    percent: float = Field(alias="prozent")
    per_hour: float = Field(alias="je_stunde")
    resets_in_hours: int = Field(alias="neu_in_stunden")


class ScriptLimits(_Entry):
    week: ScriptLimit = Field(alias="woche")
    five_hours: ScriptLimit = Field(alias="fuenf_stunden")


class ScriptPlace(_Entry):
    """Ein Ordner ohne Büro, in dem schon eine Sitzung lief."""

    folder: str = Field(alias="ordner")
    hours_ago: float = Field(alias="vor_stunden")
    files: tuple[str, ...] = Field(alias="dateien", default=())


class ScriptPast(_Entry):
    """Ein Tag vor dem Beginn, an dem das Büro dasselbe Drehbuch mitschrieb."""

    days_ago: int = Field(alias="vor_tagen", gt=0)
    shut: tuple[tuple[int, int], ...] = Field(alias="zu", default=())
    """Von welcher bis vor welche Sekunde das Büro geschlossen war."""


class Script(_Entry):
    language: Language = Field(alias="sprache", default=Language.GERMAN)
    begin: datetime = Field(alias="beginn")
    time_lapse: int = Field(alias="zeitraffer")
    """So viele Sekunden des erfundenen Tages vergehen in einer echten."""
    duration: int = Field(alias="dauer")
    machine: ScriptMachine = Field(alias="last")
    answer: ScriptAnswer = Field(alias="je_antwort")
    limits: ScriptLimits
    codex_limits: ScriptLimits
    """Vom Abo, mit dem Codex läuft."""
    alerts: tuple[ScriptAlert, ...] = Field(alias="warnungen")
    """Für den ganzen PC; die eines Büros stehen dort."""
    reply: str = Field(alias="antwort")
    """Das sagt jeder, dem der Nutzer aus dem Büro schreibt."""
    handing_over: tuple[Step, ...] = Field(alias="uebergibt", min_length=1)
    """Was jemand tut, den der Nutzer um eine Übergabe bat, in Sekunden ab der Nachricht. Wer
    `schreibt`, schreibt an der Übergabe."""
    handed_over: str = Field(alias="uebergabe")
    """Was er dabei an jede seiner Karten schreibt."""
    taking_over: tuple[Step, ...] = Field(alias="uebernimmt")
    """Was die frische Sitzung danach tut, in Sekunden, seit sie kam."""
    going_on: tuple[Step, ...] = Field(alias="macht_weiter")
    """Was jemand mit der nächsten Karte tut, in Sekunden ab der Nachricht, die ihn weckte."""
    finishing: tuple[Step, ...] = Field(alias="macht_feierabend", min_length=1)
    """Was jemand zum Feierabend tut, in Sekunden, seit er davon hörte. Mit dem letzten Schritt ist
    er fertig, kurz davor steht seine Übergabe am Board."""
    measuring: tuple[Step, ...] = Field(alias="misst", min_length=1)
    """Ebenso, was der Prüfer im Meeting tut. Mit dem vorletzten Schritt steht das Ergebnis da."""
    evening_handovers: dict[str, str] = Field(alias="feierabend_uebergaben")
    """Je Rolle. Wer fehlt, schreibt `handed_over`."""
    offices: tuple[ScriptOffice, ...] = Field(alias="bueros")
    past: tuple[ScriptPast, ...] = Field(alias="vortage", min_length=1)
    """Fehlt ein Tag dazwischen, war das Büro an ihm zu."""
    recent: tuple[ScriptPlace, ...] = Field(alias="zuletzt")
    """Das Neueste zuerst. Auch die beiden Büros stehen darin, für den, der sie schließt."""


def load_script(path: Path, language: Language = Language.GERMAN) -> Script:
    """In einer anderen Sprache sagt `arbeitstag.<sprache>.json` zu jedem Text, wie er dort heißt.
    Dateien und Schlüssel bleiben, wie sie sind; auch die Büros sprechen dann diese Sprache."""
    script = json.loads(path.read_bytes())
    if language is not Language.GERMAN:
        script = _translated(script, json.loads(path.with_suffix(f".{language}.json").read_bytes()))
    read = Script.model_validate_json(json.dumps(script))
    return read.model_copy(update={"language": language})


def _translated(part: object, words: Mapping[str, str], *, by_role: bool = False) -> object:
    """`by_role`: Die Schlüssel sind Rollen und heißen auch anders, sonst sind es Feldnamen."""
    match part:
        case dict():
            fields = cast("dict[str, object]", part)
            return {
                words.get(key, key) if by_role else key: _translated(
                    value, words, by_role=key in ("modelle", "tische")
                )
                for key, value in fields.items()
            }
        case list():
            return [_translated(each, words) for each in cast("list[object]", part)]
        case str():
            return words.get(part, part)
        case _:
            return part


def without_board(script: Script) -> Script:
    """So sieht ein Büro aus, dessen Aufgaben noch niemand aus `AUFGABEN.md` geholt hat."""
    offices = tuple(office.model_copy(update={"board": None}) for office in script.offices)
    return script.model_copy(update={"offices": offices})
