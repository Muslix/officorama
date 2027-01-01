"""Jede Nachricht einer laufenden Sitzung an das Board kommt unter diesem Namen an."""

import runpy

if __name__ == "__main__":
    runpy.run_module("officorama.board.adapters.mcp_call", run_name="__main__")
