"""What differs between systems when a program of ours is started: the encoding of its pipes, and Python's name."""

from __future__ import annotations

import os
import sys

#: How a person on this system starts Python. On Windows ``python3`` opens the Microsoft Store.
PYTHON = "py -3" if os.name == "nt" else "python3"


def use_utf8() -> None:
    """Read and write UTF-8 through pipes, and have the programs that this one starts do the same.

    On Windows a pipe has the encoding of the country (cp1252, cp936), and agents read our output through pipes, in
    UTF-8: a single character outside that encoding ended the program. A terminal keeps its own encoding, and so does
    what somebody asked for. What a terminal cannot show becomes ``?``. Windows calls NUL a terminal as well.
    """
    if os.environ.get("PYTHONIOENCODING"):
        return
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if not hasattr(stream, "reconfigure"):
            continue
        if not stream.isatty():
            stream.reconfigure(encoding="utf-8", errors=stream.errors)
            if stream is sys.stdout:
                os.environ["PYTHONIOENCODING"] = "utf-8"
        elif stream is sys.stdout:
            stream.reconfigure(errors="replace")
