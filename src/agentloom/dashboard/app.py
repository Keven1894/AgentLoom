"""Deprecated: the KG dashboard is now the workbench (``agentloom ui``).

``agentloom.dashboard.app:app`` still works for one minor release and serves the
workbench for the instance the tools resolve, so an old
``uvicorn agentloom.dashboard.app:app --port 8000`` command keeps working. Use
``agentloom ui`` instead; it is removed in the next minor release.
"""

from __future__ import annotations

import warnings

from agentloom.instance import find_root
from agentloom.workbench import create_app

warnings.warn(
    "agentloom.dashboard.app is deprecated; run `agentloom ui` (the workbench) instead",
    DeprecationWarning,
    stacklevel=2,
)

#: The old launch line passed ``--port 8000`` to uvicorn, so the port is not
#: known here; any loopback port is accepted.
app = create_app(find_root()[0], port=None)
