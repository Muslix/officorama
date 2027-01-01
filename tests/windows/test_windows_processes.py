"""Auf einem echten Windows: Wer lebt, und stimmt die Startzeit mit der Messung überein?"""

import os
import subprocess
import sys

import pytest

from officorama.last.adapters.windows import WindowsLoadSource
from officorama.sitzungen.adapters.windows_processes import WindowsProcesses

pytestmark = pytest.mark.windows


def test_the_start_is_the_same_number_the_measurement_sees() -> None:
    """Und damit dieselbe wie `procStart`, denn dagegen prüft auch die Messung."""
    here = WindowsLoadSource().snapshot().processes[os.getpid()]
    assert WindowsProcesses().started(os.getpid()) == here.started


def test_an_ended_process_is_gone_even_while_somebody_holds_it() -> None:
    processes = WindowsProcesses()
    with subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE) as child:
        assert processes.started(child.pid)
        child.communicate(b"\n")
        assert processes.started(child.pid) is None  # `child` hält ihn noch offen.


def test_a_number_nobody_has_is_no_process() -> None:
    # Windows vergibt nur Vielfache von vier.
    assert WindowsProcesses().started(3) is None
