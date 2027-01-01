"""Welche Sprache Windows anzeigt."""

import re

import pytest

from officorama.buero.adapters.windows_language import windows_language

pytestmark = pytest.mark.windows


def test_windows_names_its_language() -> None:
    assert re.fullmatch(r"[a-z]{2,3}(_[A-Za-z]+)+", windows_language())
