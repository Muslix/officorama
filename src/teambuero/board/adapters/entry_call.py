"""Den Einstieg ruft eine laufende Sitzung unter diesem Namen auf, bis sie endet."""

import runpy

if __name__ == "__main__":
    runpy.run_module("officorama.board.adapters.entry_call", run_name="__main__")
