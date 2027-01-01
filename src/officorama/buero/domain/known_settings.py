"""Alles, was sich einstellen lässt. Jeder neue Schalter oder Wert wird hier angemeldet (ADR 0046).

Die Texte stehen in `shared/texts/`. Mehr braucht es nicht: Prüfung, Speichern in
`einstellungen.json`, die Zeile in der Ansicht „Einstellungen“, Suche, Zurücksetzen und die Datei
zum Mitnehmen entstehen daraus.
"""

from dataclasses import replace

from officorama.buero.domain.catching import AFTER, MOST_AFTER
from officorama.buero.domain.dispatch import AT_ONCE, MOST_AT_ONCE, WEEK
from officorama.buero.domain.freshness import LEAST, MOST, SMALL, Mode
from officorama.buero.domain.merging import LONGEST_CHECK, MINUTES, MOST_MINUTES
from officorama.buero.domain.offices import name_of
from officorama.buero.domain.overlaps import SHARED_FILES
from officorama.buero.domain.readings import Office, WallColour
from officorama.buero.domain.rhythm import MEETING_AFTER, MOST_BETWEEN, Rhythm
from officorama.buero.domain.settings import (
    Area,
    Choice,
    Elsewhere,
    Folder,
    Line,
    Lines,
    Number,
    OfficeSetting,
    Option,
    Plain,
    Setting,
    Switch,
    UnfitValueError,
)
from officorama.buero.domain.strain import FULL, LASTS
from officorama.last.domain.godot import PLACES
from officorama.last.domain.programs import GODOT
from officorama.plaetze.domain.limits import limits_of, written
from officorama.shared.language import Language, Sentence, sentence
from officorama.steuerung.domain.models import (
    EFFORTS,
    MODELS,
    PRESET,
    ModelChoice,
    UnknownModelError,
)

LONGEST_NAME = 80
"""Länger darf ein Büro nicht heißen."""
_THOUSAND = 1000
BY_USER, BY_LEAD = "nutzer", "leitung"

LANGUAGE = Setting(
    "sprache",
    Area.GENERAL,
    Choice((Option("de", "Deutsch"), Option("en", "English"))),
    sentence("setting.language"),
    sentence("setting.language_does"),
)
BRIGHTNESS = Setting(
    "helligkeit",
    Area.GENERAL,
    Choice(
        (
            Option("system", sentence("setting.like_windows")),
            Option("hell", sentence("setting.light")),
            Option("dunkel", sentence("setting.dark")),
        )
    ),
    sentence("setting.brightness"),
    sentence("setting.brightness_does"),
    "system",
)
MOTION = Setting(
    "bewegung",
    Area.GENERAL,
    Switch(),
    sentence("setting.motion"),
    sentence("setting.motion_does"),
    default=True,
)
SOUND = Setting(
    "ton",
    Area.GENERAL,
    Switch(),
    sentence("setting.sound"),
    sentence("setting.sound_does"),
    default=False,
)
NOTICES = Setting(
    "mitteilungen",
    Area.GENERAL,
    Switch(),
    sentence("setting.notices"),
    sentence("setting.notices_does"),
    default=False,
)
VOLUME = Setting(
    "lautstaerke",
    Area.GENERAL,
    Number(0, 100, sentence("setting.percent")),
    sentence("setting.volume"),
    sentence("setting.volume_does"),
    70,
)
TERMINALS = Setting(
    "terminals",
    Area.GENERAL,
    Choice(
        (
            Option("im_hintergrund", sentence("setting.in_background")),
            Option("mit_fenster", sentence("setting.with_window")),
        )
    ),
    sentence("setting.terminals"),
    sentence("setting.terminals_does"),
    "im_hintergrund",
)
AUTOSTART = Setting(
    "autostart",
    Area.GENERAL,
    Switch(),
    sentence("setting.autostart"),
    sentence("setting.autostart_does"),
    default=False,
)
"""Die einzige, die nicht in der Datei steht: Windows merkt sie sich selbst."""
BACKUPS = Setting(
    "sicherungen",
    Area.DATA,
    Folder(),
    sentence("setting.backups"),
    sentence("setting.backups_does"),
)
RETENTION = Setting(
    "aufbewahrung",
    Area.DATA,
    Number(7, 365, sentence("setting.days")),
    sentence("setting.retention"),
    sentence("setting.retention_does"),
    30,
)
RESTORE = Setting(
    "wiederherstellen",
    Area.DATA,
    Elsewhere("backups"),
    sentence("setting.restore"),
    sentence("setting.restore_does"),
)
SLOTS = Setting(
    "plaetze",
    Area.GENERAL,
    Lines(20, 80, lambda rows: written(limits_of(rows))),
    sentence("setting.slots"),
    sentence("setting.slots_does"),
    (f"{GODOT}: {PLACES}",),
)
LOAD_FULL = Setting(
    "last_voll",
    Area.GENERAL,
    Number(50, 100, sentence("setting.percent")),
    sentence("setting.load_full"),
    sentence("setting.load_full_does"),
    FULL,
)
LOAD_LASTS = Setting(
    "last_dauer",
    Area.GENERAL,
    Number(10, 600, sentence("setting.seconds")),
    sentence("setting.load_lasts"),
    sentence("setting.load_lasts_does"),
    LASTS,
)
LOOK_FOR_UPDATES = Setting(
    "nach_updates_sehen",
    Area.ABOUT,
    Switch(),
    sentence("setting.updates"),
    sentence("setting.updates_does"),
    default=True,
)
DIAGNOSIS = Setting(
    "diagnose",
    Area.ABOUT,
    Elsewhere("diagnosis"),
    sentence("setting.diagnosis"),
    sentence("setting.diagnosis_does"),
)

GENERAL = (
    BRIGHTNESS,
    LANGUAGE,
    MOTION,
    SOUND,
    NOTICES,
    VOLUME,
    TERMINALS,
    AUTOSTART,
    SLOTS,
    LOAD_FULL,
    LOAD_LASTS,
    BACKUPS,
    RETENTION,
    RESTORE,
    LOOK_FOR_UPDATES,
    DIAGNOSIS,
)


def _exact(model: str) -> bool:
    try:
        return ModelChoice(model, PRESET.effort).model == model
    except UnknownModelError:
        return False


def with_everyone(office: Office, choice: ModelChoice) -> Office:
    """Wer eine eigene Wahl hat, behält sie, solange sie sich noch unterscheidet."""
    models = office.models
    roles = {role: own for role, own in models.roles.items() if own != choice}
    return replace(office, models=replace(models, everyone=choice, roles=roles))


def _with_model(office: Office, model: Plain) -> Office:
    return with_everyone(office, replace(office.models.everyone, model=str(model)))


def _with_effort(office: Office, effort: Plain) -> Office:
    return with_everyone(office, replace(office.models.everyone, effort=str(effort)))


def _with_way(office: Office, way: Plain) -> Office:
    return replace(office, freshness=replace(office.freshness, mode=Mode(str(way))))


def _with_small(office: Office, thousands: Plain) -> Office:
    small = int(str(thousands)) * _THOUSAND
    return replace(office, freshness=replace(office.freshness, small=small))


def _with_dispatch(office: Office, on: Plain) -> Office:
    """Wer es einschaltet, will nicht mehr auf den nächsten Morgen warten."""
    before = office.dispatch
    resting = before.resting if before.on == on else None
    return replace(office, dispatch=replace(before, on=on is True, resting=resting))


def _with_at_once(office: Office, people: Plain) -> Office:
    return replace(office, dispatch=replace(office.dispatch, at_once=int(str(people))))


def _with_week(office: Office, percent: Plain) -> Office:
    return replace(office, dispatch=replace(office.dispatch, week=int(str(percent))))


def _merging_alone(office: Office, on: Plain) -> Office:
    if on is True and not office.merging.check:
        raise UnfitValueError(sentence("setting.merge_alone_needs_check"))
    return replace(office, merging=office.merging.by_itself(on=on is True))


def _stands(office: Office) -> Sentence | None:
    stands = office.merging.alone and office.merging.stop
    return sentence("setting.merge_alone_stands") if stands else None


def _rests(office: Office) -> Sentence | None:
    resting = office.dispatch.on and office.dispatch.resting
    return sentence("setting.dispatch_rests") if resting else None


def with_tokens(office: Office, tokens: object) -> Office:
    """Die Datei nennt Tokens, die Einstellung zählt in Tausend. Es gelten dieselben Grenzen."""
    if not isinstance(tokens, int) or isinstance(tokens, bool) or not LEAST <= tokens <= MOST:
        raise UnfitValueError(sentence("setting.out_of_bounds", least=LEAST, most=MOST))
    return replace(office, freshness=replace(office.freshness, small=tokens))


def _own_choices(office: Office) -> Sentence | None:
    roles = office.models.roles.items()
    if not roles:
        return None
    who = "; ".join(f"{role} ({own.model}, {own.effort})" for role, own in sorted(roles))
    return sentence("setting.own_models", who=who)


def _with_shared(office: Office, files: Plain) -> Office:
    rows = files if isinstance(files, tuple) else ()
    return replace(office, shared_files=None if rows == SHARED_FILES else rows)


def _of_office(key: str, kind: Elsewhere, name: Sentence, explains: Sentence) -> OfficeSetting:
    setting = Setting(key, Area.OFFICE, kind, name, explains)
    return OfficeSetting(setting, lambda _: None, lambda office, _: office, lambda _: None)


NAME = OfficeSetting(
    Setting(
        "name",
        Area.OFFICE,
        Line(LONGEST_NAME),
        sentence("setting.name"),
        sentence("setting.name_does"),
    ),
    lambda office: office.name,
    lambda office, name: replace(office, name=str(name) or name_of(office.folder)),
    lambda office: name_of(office.folder),
)
WALL = OfficeSetting(
    Setting(
        "wandfarbe",
        Area.OFFICE,
        Choice(
            (
                Option(WallColour.SAGE, sentence("setting.sage")),
                Option(WallColour.SKY, sentence("setting.sky")),
                Option(WallColour.HEATHER, sentence("setting.heather")),
                Option(WallColour.CLAY, sentence("setting.clay")),
                Option(WallColour.SAND, sentence("setting.sand")),
                Option(WallColour.SLATE, sentence("setting.slate")),
            )
        ),
        sentence("setting.wall"),
        sentence("setting.wall_does"),
    ),
    lambda office: office.wall.value,
    lambda office, wall: replace(office, wall=WallColour(str(wall))),
    lambda _: None,
)
SPOKEN = OfficeSetting(
    Setting(
        "sprache_im_projekt",
        Area.OFFICE,
        Choice((Option("de", "Deutsch"), Option("en", "English"))),
        sentence("setting.spoken"),
        sentence("setting.spoken_does"),
    ),
    lambda office: office.language.value,
    lambda office, language: replace(office, language=Language(str(language))),
    # Ab Werk gilt, was das Büro beim Eröffnen im Projekt las. Ein Zurück dorthin gibt es nicht.
    lambda _: None,
)
MODEL = OfficeSetting(
    Setting(
        "modell",
        Area.OFFICE,
        Choice(tuple(Option(model, model.capitalize()) for model in MODELS), _exact),
        sentence("setting.model"),
        sentence("setting.model_does"),
    ),
    lambda office: office.models.everyone.model,
    _with_model,
    lambda _: PRESET.model,
    _own_choices,
)
EFFORT = OfficeSetting(
    Setting(
        "aufwand",
        Area.OFFICE,
        Choice(tuple(Option(effort, effort) for effort in EFFORTS)),
        sentence("setting.effort"),
        sentence("setting.effort_does"),
    ),
    lambda office: office.models.everyone.effort,
    _with_effort,
    lambda _: PRESET.effort,
)
ROLES = _of_office(
    "rollen",
    Elsewhere("crew", sentence("setting.new_role")),
    sentence("setting.roles"),
    sentence("setting.roles_does"),
)
CHECKS_ALONG = _of_office(
    "prueft_mit",
    Elsewhere("crew"),
    sentence("setting.checks_along"),
    sentence("setting.checks_along_does"),
)
SQUADS = _of_office(
    "teams", Elsewhere("squads"), sentence("setting.squads"), sentence("setting.squads_does")
)
TEMPLATES = _of_office(
    "vorlagen",
    Elsewhere("starting"),
    sentence("setting.templates"),
    sentence("setting.templates_does"),
)
RECURRING = _of_office(
    "wiederkehrend",
    Elsewhere("recurring"),
    sentence("setting.recurring"),
    sentence("setting.recurring_does"),
)
SLIM = _of_office(
    "schlank", Elsewhere("slim"), sentence("setting.slim"), sentence("setting.slim_does")
)
MEDIA = _of_office(
    "mediathek", Elsewhere("media"), sentence("setting.media"), sentence("setting.media_does")
)
AFTER_CARD = OfficeSetting(
    Setting(
        "nach_der_karte",
        Area.OFFICE,
        Choice(
            (
                Option(Mode.OFF, sentence("setting.after_card_nothing")),
                Option(Mode.ASK, sentence("setting.after_card_ask")),
                Option(Mode.ALONE, sentence("setting.after_card_alone")),
            )
        ),
        sentence("setting.after_card"),
        sentence("setting.after_card_does"),
    ),
    lambda office: office.freshness.mode.value,
    _with_way,
    lambda _: Mode.ASK.value,
)
MEETINGS = OfficeSetting(
    Setting(
        "meeting",
        Area.OFFICE,
        Choice(
            (
                Option(Rhythm.EVENING, sentence("setting.meeting_evening")),
                Option(Rhythm.TASKS, sentence("setting.meeting_tasks")),
                Option(Rhythm.WEEK, sentence("setting.meeting_week")),
                Option(Rhythm.BUTTON, sentence("setting.meeting_button")),
            )
        ),
        sentence("setting.meeting"),
        sentence("setting.meeting_does"),
    ),
    lambda office: office.meetings.value,
    lambda office, rhythm: replace(office, meetings=Rhythm(str(rhythm))),
    lambda _: Rhythm.EVENING.value,
)
MEETING_TASKS = OfficeSetting(
    Setting(
        "meeting_ab",
        Area.OFFICE,
        Number(1, MOST_BETWEEN, sentence("setting.tasks")),
        sentence("setting.meeting_after"),
        sentence("setting.meeting_after_does"),
    ),
    lambda office: office.due,
    lambda office, after: replace(office, meeting_after=int(str(after))),
    lambda _: MEETING_AFTER,
)


MEETING_DECIDES = OfficeSetting(
    Setting(
        "meeting_entscheidet",
        Area.OFFICE,
        Choice(
            (
                Option(BY_USER, sentence("setting.meeting_decides_you")),
                Option(BY_LEAD, sentence("setting.meeting_decides_lead")),
            )
        ),
        sentence("setting.meeting_decides"),
        sentence("setting.meeting_decides_does"),
    ),
    lambda office: BY_LEAD if office.lead_decides else BY_USER,
    lambda office, who: replace(office, lead_decides=who == BY_LEAD),
    lambda _: BY_USER,
)
"""Entschieden wird am Board, auch ohne laufendes Büro: Dorthin bringt es
`application/entrusting.py`."""
SMALL_CONTEXT = OfficeSetting(
    Setting(
        "ohne_neustart_unter",
        Area.OFFICE,
        Number(LEAST // _THOUSAND, MOST // _THOUSAND, sentence("setting.thousand_tokens")),
        sentence("setting.small_context"),
        sentence("setting.small_context_does"),
    ),
    lambda office: round(office.freshness.small / _THOUSAND),
    _with_small,
    lambda _: SMALL // _THOUSAND,
)
DISPATCH = OfficeSetting(
    Setting(
        "zustellen",
        Area.OFFICE,
        Switch(),
        sentence("setting.dispatch"),
        sentence("setting.dispatch_does"),
    ),
    lambda office: office.dispatch.on,
    _with_dispatch,
    lambda _: False,
    _rests,
)
DISPATCH_AT_ONCE = OfficeSetting(
    Setting(
        "zustellen_zugleich",
        Area.OFFICE,
        Number(1, MOST_AT_ONCE, sentence("setting.people")),
        sentence("setting.dispatch_at_once"),
        sentence("setting.dispatch_at_once_does"),
    ),
    lambda office: office.dispatch.at_once,
    _with_at_once,
    lambda _: AT_ONCE,
)
DISPATCH_WEEK = OfficeSetting(
    Setting(
        "zustellen_bis_woche",
        Area.OFFICE,
        Number(1, 100, sentence("setting.percent")),
        sentence("setting.dispatch_week"),
        sentence("setting.dispatch_week_does"),
    ),
    lambda office: office.dispatch.week,
    _with_week,
    lambda _: WEEK,
)
OF_DISPATCH = (DISPATCH, DISPATCH_AT_ONCE, DISPATCH_WEEK)
"""Was davon unterwegs ist, weiß `application/dispatching.py`: Dort gilt die Wahl sofort."""
SHARED = OfficeSetting(
    Setting(
        "gemeinsame_dateien",
        Area.OFFICE,
        Lines(50, 200),
        sentence("setting.shared"),
        sentence("setting.shared_does"),
    ),
    lambda office: SHARED_FILES if office.shared_files is None else office.shared_files,
    _with_shared,
    lambda _: SHARED_FILES,
)
COPY = OfficeSetting(
    Setting(
        "kopie_ins_projekt",
        Area.OFFICE,
        Switch(),
        sentence("setting.copy"),
        sentence("setting.copy_does"),
    ),
    lambda office: office.copy,
    lambda office, wanted: replace(office, copy=wanted is True),
    lambda _: False,
)
PULL_REQUESTS = _of_office(
    "pull_requests",
    Elsewhere("git"),
    sentence("setting.pull_requests"),
    sentence("setting.pull_requests_does"),
)
PULL_REQUESTS_TELL = OfficeSetting(
    Setting(
        "pull_requests_melden",
        Area.OFFICE,
        Switch(),
        sentence("setting.pull_requests_tell"),
        sentence("setting.pull_requests_tell_does"),
    ),
    lambda office: office.connection.tells,
    lambda office, tells: replace(
        office, connection=replace(office.connection, tells=tells is True)
    ),
    lambda _: True,
)
CHECK = OfficeSetting(
    Setting(
        "pruefbefehl",
        Area.OFFICE,
        Line(LONGEST_CHECK),
        sentence("setting.check"),
        sentence("setting.check_does"),
    ),
    lambda office: office.merging.check,
    lambda office, check: replace(office, merging=office.merging.checking_with(str(check))),
    lambda _: "",
)
CHECK_MINUTES = OfficeSetting(
    Setting(
        "pruefbefehl_minuten",
        Area.OFFICE,
        Number(1, MOST_MINUTES, sentence("setting.minutes")),
        sentence("setting.check_minutes"),
        sentence("setting.check_minutes_does"),
    ),
    lambda office: office.merging.minutes,
    lambda office, minutes: replace(
        office, merging=replace(office.merging, minutes=int(str(minutes)))
    ),
    lambda _: MINUTES,
)
MERGE_ALONE = OfficeSetting(
    Setting(
        "von_selbst_zusammenfuehren",
        Area.OFFICE,
        Switch(),
        sentence("setting.merge_alone"),
        sentence("setting.merge_alone_does"),
    ),
    lambda office: office.merging.alone,
    _merging_alone,
    lambda _: False,
    _stands,
)
OF_MERGING = (CHECK, CHECK_MINUTES, MERGE_ALONE)
"""Was davon gerade läuft, weiß `application/queueing.py`: Dort gilt die Wahl sofort."""
MAIN_HINTS = OfficeSetting(
    Setting(
        "hauptbranch_hinweise",
        Area.OFFICE,
        Switch(),
        sentence("setting.main_hints"),
        sentence("setting.main_hints_does"),
    ),
    lambda office: office.catching.hints,
    lambda office, hints: replace(office, catching=replace(office.catching, hints=hints is True)),
    lambda _: True,
)
CATCH_UP_AFTER = OfficeSetting(
    Setting(
        "aufholen_ab",
        Area.OFFICE,
        Number(1, MOST_AFTER, sentence("setting.commits")),
        sentence("setting.catch_up_after"),
        sentence("setting.catch_up_after_does"),
    ),
    lambda office: office.catching.after,
    lambda office, after: replace(office, catching=replace(office.catching, after=int(str(after)))),
    lambda _: AFTER,
)
CARRIES_ON = OfficeSetting(
    Setting(
        "macht_weiter",
        Area.OFFICE,
        Switch(),
        sentence("setting.carries_on"),
        sentence("setting.carries_on_does"),
    ),
    lambda office: office.carries_on,
    lambda office, wanted: replace(office, carries_on=wanted is True),
    lambda _: True,
)
MEDIA_NEWS = OfficeSetting(
    Setting(
        "neue_medien",
        Area.OFFICE,
        Switch(),
        sentence("setting.media_news"),
        sentence("setting.media_news_does"),
        default=True,
    ),
    lambda office: office.media_news,
    lambda office, wanted: replace(office, media_news=wanted is True),
    lambda _: True,
)

OF_OFFICE = (
    NAME,
    WALL,
    SPOKEN,
    MODEL,
    EFFORT,
    ROLES,
    SQUADS,
    TEMPLATES,
    CARRIES_ON,
    AFTER_CARD,
    SMALL_CONTEXT,
    *OF_DISPATCH,
    RECURRING,
    MEETINGS,
    MEETING_TASKS,
    MEETING_DECIDES,
    CHECKS_ALONG,
    SLIM,
    MEDIA,
    MEDIA_NEWS,
    SHARED,
    COPY,
    PULL_REQUESTS,
    PULL_REQUESTS_TELL,
    *OF_MERGING,
    MAIN_HINTS,
    CATCH_UP_AFTER,
)
