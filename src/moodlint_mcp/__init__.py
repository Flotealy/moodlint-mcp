"""MCP server for Moodle IP Paris, built on moodlint."""

from __future__ import annotations

import sys


def main() -> None:
    """`moodlint-mcp` runs the server (stdio); `moodlint-mcp login|logout|status` manages the session."""
    if len(sys.argv) > 1 and sys.argv[1] in ("login", "logout", "status"):
        from .login import main as login_main

        sys.exit(login_main(sys.argv[1:]))
    from .server import run

    run()
