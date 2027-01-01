"""Verbrauch nach der Preisliste (docs/spec.md, 3.7)."""

import pytest

from officorama.sitzungen.domain.tokens import Tokens, is_known, weighted

MILLION = 1_000_000


@pytest.mark.parametrize(
    ("model", "weights"),
    [
        ("claude-opus-5-6", (1, 1.25, 2, 0.05, 5)),
        ("claude-sonnet-5-6", (0.5, 0.625, 1, 0.025, 2.5)),
        ("claude-fable-5-2", (2, 2.5, 4, 0.05, 10)),
        ("claude-opus-5-6[1m]", (1, 1.25, 2, 0.05, 5)),
        ("claude-haiku-4-5-20251001", (0.25, 0.3125, 0.5, 0.025, 1.25)),
        ("gibt-es-nicht", (1, 1.25, 2, 0.05, 5)),
    ],
)
def test_each_kind_of_token_has_its_weight(model: str, weights: tuple[float, ...]) -> None:
    kinds = [
        Tokens(input=MILLION),
        Tokens(cache_write_5m=MILLION),
        Tokens(cache_write_1h=MILLION),
        Tokens(cache_read=MILLION),
        Tokens(output=MILLION),
    ]
    assert [weighted(model, each) / MILLION for each in kinds] == pytest.approx(weights)


def test_a_long_prompt_makes_haiku_dearer() -> None:
    assert weighted("claude-haiku-5-5", Tokens(cache_read=100_000)) == pytest.approx(250)
    assert weighted("claude-haiku-5-5", Tokens(cache_read=100_001)) == pytest.approx(1250.0125)
    assert weighted("claude-haiku-5-5", Tokens(output=200_000)) == pytest.approx(25_000)


def test_unknown_models() -> None:
    assert is_known("claude-opus-5-6")
    assert not is_known("claude-opus-5-7")
    assert not is_known("")


def test_tokens_add_up() -> None:
    both = Tokens(1, 2, 3, 4, 5) + Tokens(10, 20, 30, 40, 50)
    assert both == Tokens(11, 22, 33, 44, 55)
    assert (both.cache_write, both.prompt, both.total) == (55, 110, 165)
