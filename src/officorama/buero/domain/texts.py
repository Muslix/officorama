"""Im Stand steht von langen Texten nur der Anfang. Hier ist der ganze, solange das Büro ihn hat."""

from collections.abc import Iterator

from officorama.buero.domain.state import Member, State
from officorama.verlauf.domain.recording import Said


def whole_text(state: State, person: str, text: str) -> str | None:
    """Zu einer Kennung aus `nachrichten`, `post` oder `commits_heute` dieser Person."""
    for office in state.offices:
        for member in office.members:
            if member.person.id == person:
                return dict(_texts(member)).get(text)
    return None


def remembered(state: State, said: Said) -> str | None:
    """Eine Nachricht aus dem Verlauf, wenn sich noch jemand aus dem Stand an sie erinnert."""
    wanted = (said.at, said.sender, said.recipient)
    for office in state.offices:
        for member in office.members:
            for message in member.person.messages:
                same = (message.at, message.sender, message.recipient) == wanted
                if same and said.is_beginning_of(message.text):
                    return message.text
    return None


def _texts(member: Member) -> Iterator[tuple[str, str]]:
    yield from ((commit.id, commit.title) for commit in member.commits or ())
    yield from ((letter.id, letter.text) for letter in member.person.letters)
    yield from ((message.id, message.text) for message in member.person.messages)
