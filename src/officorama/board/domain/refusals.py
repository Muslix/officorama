"""Warum am Board etwas nicht geht. Die Sätze dazu stehen im Katalog (ADR 0024)."""

from enum import Enum

from officorama.board.domain.card import Card, Question
from officorama.shared.language import Sentence, Value, sentence


class BoardError(Exception):
    """Das Board lässt sich gerade nicht lesen oder schreiben."""

    def __init__(self, problem: Sentence) -> None:
        super().__init__(problem.key)
        self.problem = problem
        """Ein Satzteil: Er steht auch hinter dem Namen der Quelle."""


class DamagedError(BoardError):
    """Die Datei ist keine Datenbank mehr oder in sich nicht stimmig."""


class Reason(Enum):
    """Der Wert ist der Schlüssel des Satzes."""

    UNKNOWN = "cards.unknown"
    HIDDEN = "cards.hidden"
    NO_CARD = "cards.no_card"
    NO_QUESTION = "cards.no_question"
    NO_INSIGHT = "cards.no_insight"
    NOTHING_TO_WAIT_FOR = "cards.nothing_to_wait_for"
    ONLY_QUESTIONS = "cards.only_questions"
    NO_CHOICE = "cards.no_choice"
    NOT_AN_ANSWER = "cards.not_an_answer"

    TAKEN = "cards.taken"
    HELD = "cards.held"
    NOT_YOURS = "cards.not_yours"
    NOT_LAST_BUILDER = "cards.not_last_builder"
    WRONG_COLUMN = "cards.wrong_column"
    INCOMPLETE = "evidence.refused"
    """Beim Abgeben fehlt etwas, und die Sitzung nennt keinen Grund."""
    START = "cards.start"
    UNASSIGNED = "cards.unassigned"
    FOR_OTHERS = "cards.for_others"
    WAITS = "cards.waits"
    EXAMINER = "cards.examiner"
    """Für ihn ist nie eine Karte."""
    WHICH_CARD = "cards.which_card"
    REPLACED = "cards.replaced"
    CIRCLE = "cards.circle"
    STALE = "cards.stale"

    ONLY_LEAD = "cards.only_lead"
    ONLY_USER = "cards.only_user"
    BUILT_IT = "cards.built_it"
    USER_DECIDES = "cards.user_decides"
    """Aus einer Idee wird nur durch den Nutzer eine Aufgabe."""
    USER_DECIDED = "cards.user_decided"
    """Was er entschieden hat, ändert keine Sitzung."""
    TWIN = "cards.twin"
    DECLINED = "cards.declined"
    NOT_YOUR_INSIGHT = "cards.not_your_insight"

    NO_COMMISSION = "cards.no_commission"
    COMMISSION_HIDDEN = "cards.commission_hidden"
    COMMISSION_RUNS = "cards.commission_runs"
    COMMISSION_WITHOUT_CARDS = "cards.commission_without_cards"
    ONLY_USER_COMMISSIONS = "cards.only_user_commissions"

    NO_OBSERVATION = "cards.no_observation"
    OBSERVATION_CLOSED = "cards.observation_closed"

    MISSING = "cards.missing"
    TOO_LONG = "cards.too_long"
    TOO_MANY = "cards.too_many"
    ANSWERS = "cards.answers"
    RECOMMENDATION = "cards.recommendation"

    FILE_MISSING = "cards.file_missing"
    FILE_OUTSIDE = "cards.file_outside"
    FILE_NO_MEDIUM = "cards.file_no_medium"
    FILES_UNKNOWN = "cards.files_unknown"
    """Wo das Projekt liegt, lässt sich gerade nicht nachlesen."""

    NOT_MOVED = "move.not_moved"
    """Das Büro hat nie eine `AUFGABEN.md` übernommen."""
    MOVED_ALREADY = "move.already"
    NO_SHEET = "move.no_sheet"
    SHEET_CHANGED = "move.sheet_changed"
    NO_RULES = "bring.nothing"
    RULES_CHANGED = "bring.changed"

    ONLY_EXAMINER = "measure.only_examiner"
    NO_CHANGE = "measure.no_change"
    NO_CASE = "measure.no_case"
    CHANGE_KNOWN = "measure.change_known"
    CASE_KNOWN = "measure.case_known"
    NOTHING_BEFORE = "measure.refused_nothing_before"
    ENOUGH = "measure.enough"
    IN_FUTURE = "measure.in_future"
    VALUE = "measure.value"
    COUNTS_ITSELF = "measure.counts_itself"

    NO_MEETING = "meeting.none"
    MEETING_RUNS = "meeting.runs"
    CHANGE_WAITS = "meeting.change_waits"
    ONE_CHANGE = "meeting.one_change"
    CHANGE_DECIDED = "meeting.change_decided"
    CHANGE_FOR_USER = "meeting.for_user"
    OWN_CHANGE = "meeting.own_change"
    """Niemand bestätigt, was er selbst vorschlug."""

    NO_GUIDELINE = "guide.unknown"
    GUIDELINE_KNOWN = "guide.known"
    GUIDELINE_DECIDED = "guide.decided"
    GUIDELINE_STALE = "guide.stale"
    GUIDELINES_FULL = "guide.full"

    NO_RECURRING = "recurring.unknown"
    RECURRING_KNOWN = "recurring.known"
    RECURRING_STALE = "recurring.stale"
    RECURRING_FULL = "recurring.full"
    RECURRING_DAY = "recurring.day"

    NO_BACKUP = "backup.gone"
    MOVED_ON = "backup.moved_on"


class RefusedError(Exception):
    """Geändert ist dann nichts."""

    def __init__(self, reason: Reason, number: int | None = None, **values: Value) -> None:
        super().__init__(reason.value)
        self.reason = reason
        if number is not None:
            values["number"] = str(number)  # Ein Name, keine Menge: nie „1.234“.
        self.sentence = sentence(reason.value, **values)


class StaleError(RefusedError):
    """Wer auf einer alten Fassung schreibt, bekommt die neue zurück."""

    def __init__(self, current: Card | Question) -> None:
        super().__init__(Reason.STALE, number=current.number)
        self.current = current
