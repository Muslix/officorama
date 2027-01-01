"""Wie die Arten des Wissens heißen."""

from collections.abc import Mapping

from officorama.board.domain.insight import Kind
from officorama.shared.language import Sentence, sentence

KINDS: Mapping[Kind, Sentence] = {
    Kind.DECISION: sentence("insight.decision"),
    Kind.TECHNIQUE: sentence("insight.technique"),
    Kind.PITFALL: sentence("insight.pitfall"),
}
