"""Diesen Pfad startet eine Sitzung von früher, wenn sie sich neu mit dem Board verbindet."""

import os
import runpy

if __name__ == "__main__":
    sources = os.path.join(os.path.dirname(os.path.abspath(__file__)), *[os.pardir] * 3)
    server = os.path.join(sources, "officorama", "board", "adapters", "mcp_server.py")
    runpy.run_path(os.path.abspath(server), run_name="__main__")
