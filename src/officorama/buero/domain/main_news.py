"""Der stille Hinweis, dass der Hauptbranch weiter ist (docs/adr/0066)."""

from collections.abc import Iterable, Sequence
from dataclasses import replace

from officorama.board.domain.catching_up import named_files
from officorama.board.domain.named_files import is_shared
from officorama.buero.domain.commits import card_in, card_of_branch
from officorama.git.domain.drift import Arrival
from officorama.shared.language import Language, Sentence, sentence, speaking
from officorama.steuerung.domain.post import without_password

SHOWN = 5
"""So viele Commits nennt ein Hinweis höchstens."""
TITLE = 100
_HEAD = sentence("main_news.head")


def concerning(news: Iterable[Arrival], rules: Iterable[str]) -> tuple[Arrival, ...]:
    """Ohne die Dateien, die ohnehin alle ändern."""
    known = tuple(rules)
    kept = (
        replace(each, files=tuple(file for file in each.files if not is_shared(file, known)))
        for each in news
    )
    return tuple(each for each in kept if each.files)


def words_for(news: Sequence[Arrival], main: str, branch: str, language: Language) -> str:
    """In der Sprache des Büros. Titel schrieb irgendwer: Sie sehen nie nach dem Büro aus."""
    say, more = speaking(language), len(news) - SHOWN
    rows = [_row(each) for each in news[:SHOWN]]
    if more > 0:
        rows.append(sentence("main_news.more", count=more))
    end = sentence("main_news.end", main=main, branch=branch)
    return without_password("\n".join(map(say, (_HEAD, *rows, end))))


def is_main_news(text: str) -> bool:
    """Ob das Büro diesen Hinweis schrieb, in welcher Sprache auch immer."""
    return text.startswith(tuple(speaking(language)(_HEAD) for language in Language))


def _row(news: Arrival) -> Sentence:
    return sentence(
        "main_news.row",
        what=_what(news.title),
        commit=news.commit[:7],
        files=named_files(news.files),
    )


def _what(title: str) -> str | Sentence:
    """Nennt der Commit nur den Branch einer Karte, steht ihre Nummer davor."""
    short = title if len(title) <= TITLE else f"{title[: TITLE - 1].rstrip()}…"
    card = None if card_in(title) else card_of_branch(title)
    return sentence("main_news.card", number=str(card), title=short) if card else short
