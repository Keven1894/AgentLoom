"""The AgentLoom workbench (``agentloom ui``): a local, read-only view of an instance.

See ``agentloom.workbench.app`` for the panels and the safety rules.
"""

from __future__ import annotations

import sys
import threading
import webbrowser
from pathlib import Path

from agentloom.workbench.app import DEFAULT_PORT, create_app, is_loopback_bind

__all__ = ["DEFAULT_PORT", "create_app", "is_loopback_bind", "serve"]


def serve(root: Path, host: str = "127.0.0.1", port: int = DEFAULT_PORT, open_browser: bool = True) -> int:
    """Run the workbench until interrupted. Refuses a non-loopback address (exit 2)."""
    if not is_loopback_bind(host):
        print(f"[agentloom] refusing to listen on {host!r}: the workbench shows plans, graphs and session "
              "history without authentication, so it only listens on this machine (127.0.0.1).",
              file=sys.stderr)
        return 2
    import uvicorn

    url_host = "[::1]" if host.strip("[]") == "::1" else host
    url = f"http://{url_host}:{port}/"
    print(f"[agentloom] workbench for {root} at {url} (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    uvicorn.run(create_app(root, port=port), host=host.strip("[]"), port=port, log_level="warning")
    return 0
