"""CLI helper to manage the Moodle session using `.env` CAS credentials.

    moodlint-mcp login     # log in via .env and save session cookies
    moodlint-mcp status    # check if the saved session is still valid
    moodlint-mcp logout    # forget the saved session
"""

from __future__ import annotations

import argparse
import sys

from mcp.server.mcpserver.exceptions import ToolError

from . import settings
from .auth import MoodleSession

EXIT_OK, EXIT_FAILED = 0, 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="moodlint-mcp",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("command", choices=["login", "logout", "status"])
    args = parser.parse_args(argv)

    session = MoodleSession()
    try:
        if args.command == "logout":
            if settings.SESSION_FILE.exists():
                settings.SESSION_FILE.unlink()
                print(f"Session supprimée ({settings.SESSION_FILE}).")
            else:
                print("Aucune session enregistrée.")
            return EXIT_OK

        if args.command == "status":
            ok = session.is_logged_in()
            print(
                "Session valide."
                if ok
                else "Pas de session valide (reconnexion automatique via .env au prochain appel)."
            )
            return EXIT_OK if ok else EXIT_FAILED

        session.client(force_login=True)
        print(f"Connecté. Session enregistrée dans {settings.SESSION_FILE}")
        return EXIT_OK
    except ToolError as e:
        print(f"Erreur : {e}", file=sys.stderr)
        return EXIT_FAILED
    finally:
        session.drop()


if __name__ == "__main__":
    sys.exit(main())
